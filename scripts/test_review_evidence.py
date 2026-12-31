"""Offline historical replay and governance boundaries."""

import json
import unittest
from pathlib import Path

import governance


class ReviewEvidenceTests(unittest.TestCase):
    def setUp(self):
        cases = Path(__file__).with_name("historical-review-cases.json")
        self.skip, self.failure, self.subject = json.loads(cases.read_text(encoding="utf-8"))
        self.comment = self.subject["comments"][0]

    def coverage(self, subject=None):
        return governance.review_report(subject or self.subject)["review_coverage"]

    def test_skip_overrides_previous_review(self):
        result = self.coverage(self.skip)
        self.assertEqual(result["status"], "unresolved")
        self.assertEqual(result["reviews"]["coderabbit"]["outcome"], "skipped")

    def test_failure_retains_revision(self):
        result = self.coverage(self.failure)
        self.assertEqual(result["status"], "unresolved")
        self.assertEqual(result["reviews"]["codex"]["revision"], "stale")
        self.assertEqual(result["reviews"]["codex"]["outcome"], "failed")

    def test_completed_with_findings_is_only_coverage(self):
        report = governance.review_report(self.subject)
        self.assertEqual(report["review_coverage"]["status"], "covered")
        self.assertTrue(report["review_coverage"]["reviews"]["codex"]["unresolved_findings"])
        self.assertEqual(report["blocking_findings"], "unverified")
        for key in ("ci", "maintainer_approval"):
            self.assertEqual(report[key], "unknown")
        self.assertNotIn("merge", report)

    def test_ambiguous_events_retain_current_findings(self):
        head = self.subject["head"]
        self.subject["threads"] = dict(head=head, open=0, total=0)
        self.subject["blocking_findings"] = dict(head=head, status="clear")
        duplicate = dict(self.comment, id=self.comment["id"] + 1)
        duplicate["url"] = self.comment["url"].split("#")[0] + f"#issuecomment-{duplicate['id']}"
        duplicate["body"] = duplicate["body"].replace(head, "a" * 40)
        self.subject["comments"].append(duplicate)
        report = governance.review_report(self.subject)
        self.assertEqual(report["review_coverage"]["status"], "unresolved")
        self.assertEqual(report["blocking_findings"], "unverified")
        self.comment["body"] = self.comment["body"].replace(head, "b" * 40)
        self.assertEqual(governance.review_report(self.subject)["blocking_findings"], "clear")

    def test_independent_lanes(self):
        head = self.subject["head"]
        self.subject.update(ci=dict(head=head, status="failed"),
                            blocking_findings=dict(head=head, status="open"),
                            maintainer_approval=dict(head=head, status="approved", actor_type="User",
                                                     verified_maintainer=True))
        report = governance.review_report(self.subject)
        self.assertEqual(report["ci"], "failed")
        self.assertEqual(report["blocking_findings"], "open")
        self.assertEqual(report["maintainer_approval"], "approved")
        self.subject["head"] = "a" * 40
        report = governance.review_report(self.subject)
        self.assertEqual(report["maintainer_approval"], "stale")
        self.assertEqual(report["review_coverage"]["status"], "unresolved")
        self.assertEqual(report["review_coverage"]["reviews"]["codex"]["revision"], "stale")

    def test_branch_policy(self):
        self.subject["required_approvers"] = ["maintainer"]
        self.assertEqual(governance.approval_audit(self.subject)["status"], "consistent")
        self.subject["required_approvers"] += ["CodeRabbit", "chatgpt-codex-connector[bot]"]
        audit = governance.approval_audit(self.subject)
        self.assertEqual(audit["status"], "incompatible")
        self.assertEqual(len(audit["findings_only_approvers"]), 2)

    def test_bot_cannot_approve(self):
        self.subject["maintainer_approval"] = dict(head=self.subject["head"], status="approved",
                                                   actor_type="Bot", verified_maintainer=True)
        self.assertEqual(governance.review_report(self.subject)["maintainer_approval"], "unverified")

    def test_rabbit_requires_matching_range(self):
        self.skip["base"] = "50b0f49330fbc091312200e0a1814d393c84c1d4"
        comment = self.skip["comments"][0]
        comment["body"] = comment["body"].replace("> ## Review skipped", "")
        self.assertEqual(self.coverage(self.skip)["status"], "unresolved")
        old = self.skip["base"]
        comment["body"] = comment["body"].replace('"' + old + '"', '"' + self.skip["head"] + '"')
        self.assertEqual(self.coverage(self.skip)["status"], "covered")

    def test_range_requires_independent_base_and_head(self):
        comment = self.skip["comments"][0]
        start = "50b0f49330fbc091312200e0a1814d393c84c1d4"
        body = comment["body"].replace("> ## Review skipped", "").replace(
            f'"{start}"', f'"{self.skip["head"]}"')
        comment["body"] = body
        self.assertEqual(self.coverage(self.skip)["status"], "unresolved")
        self.skip["base"] = "a" * 40
        self.assertEqual(self.coverage(self.skip)["status"], "unresolved")
        self.skip["base"] = start
        comment["body"] = body.replace(f'and {self.skip["head"]}.', f'and {start}.')
        self.assertEqual(self.coverage(self.skip)["status"], "unresolved")

    def test_duplicate_provider_cannot_share_one_observation(self):
        self.subject["required_reviews"] = ["codex", "codex"]
        result = self.coverage()
        self.assertEqual(result["status"], "unresolved")
        self.assertEqual(result["reason"], "duplicate required reviews")

    def test_limits_are_unresolved(self):
        self.comment["body"] = "You have reached your Codex usage limits for code reviews."
        self.assertEqual(self.coverage()["reviews"]["codex"]["outcome"], "limited")
        self.assertEqual(self.coverage()["status"], "unresolved")

    def test_no_inference_from_check_or_label(self):
        self.subject.update(ci=dict(head=self.subject["head"], status="passed"), risk="Low")
        self.comment["body"] = "Looks good " + self.subject["head"]
        self.assertEqual(self.coverage()["status"], "unresolved")
        self.subject["comments"] = []
        self.assertEqual(self.coverage()["reviews"]["codex"]["outcome"], "missing")

    def test_wrong_subject_or_bot(self):
        self.subject["pr"] += 1
        self.assertEqual(self.coverage()["status"], "unresolved")
        self.subject["pr"] -= 1
        self.comment["user"]["id"] += 1
        self.assertEqual(self.coverage()["status"], "unresolved")

    def test_ambiguous_or_malformed(self):
        self.subject["comments"].append(self.comment)
        self.assertEqual(self.coverage()["status"], "unresolved")
        self.subject["comments"].pop()
        self.comment["body"] *= 2
        self.assertEqual(self.coverage()["status"], "unresolved")

    def test_invalid_provider_is_local_to_one_subject(self):
        for invalid in (["codex", {}], [[]], [None], [" "], "codex"):
            bad = dict(self.subject, required_reviews=invalid)
            first, second = map(governance.review_report, [bad, self.subject])
            self.assertEqual(first["review_coverage"]["status"], "unresolved")
            self.assertEqual(first["review_coverage"]["reason"], "invalid required reviews")
            self.assertEqual(second["review_coverage"]["status"], "covered")

    def test_missing_second_required_provider(self):
        self.subject["required_reviews"].append("coderabbit")
        self.assertEqual(self.coverage()["status"], "unresolved")


class HistoricalAuditTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).with_name("historical-review-audit.json")
        self.cases = {row["pr"]: row for row in json.loads(path.read_text(encoding="utf-8"))}
        later = path.with_name("historical-review-new-heads.json")
        self.later = {row["pr"]: row for row in json.loads(later.read_text(encoding="utf-8"))}

    def test_141_new_submission_preserves_coverage_with_open_findings(self):
        case = self.later[141]
        self.assertEqual(case["head"], "656772f39d99486a80cc8d15e2977a7b82a5a0b1")
        report = governance.review_report(case)
        self.assertEqual(report["review_coverage"]["status"], "covered")
        self.assertEqual(report["blocking_findings"], "open")
        self.assertEqual(report["threads"]["open"], 1)
        self.assertEqual(report["maintainer_approval"], "none")
        self.assertEqual(report["ci"], "pending")
        case["reviews"] = self.cases[141]["reviews"]
        self.assertEqual(governance.review_report(case)["review_coverage"]["status"], "unresolved")

    def test_repeated_submissions_require_distinct_valid_evidence(self):
        case = self.later[141]
        first = case["reviews"][0]
        number = first["id"] + 1
        url = first["url"].rsplit("-", 1)[0] + f"-{number}"
        case["reviews"].append(dict(first, id=number, url=url))
        result = governance.review_report(case)["review_coverage"]
        self.assertEqual(result["status"], "covered")
        self.assertEqual(result["reviews"]["coderabbit"]["submission"], url)
        for change in (dict(id=number, url=url), dict(body="invalid"), dict(url="wrong")):
            case["reviews"][0] = dict(first, **change)
            self.assertEqual(governance.review_report(case)["review_coverage"]["status"], "unresolved")

    def test_ambiguous_or_partial_run_stays_unresolved(self):
        case = self.later[141]
        run = case["rabbit_checks"][0]
        case["rabbit_checks"].append(dict(run))
        self.assertEqual(governance.review_report(case)["review_coverage"]["status"], "unresolved")
        case["rabbit_checks"].pop()
        run["started_at"] = "2026-12-20T17:00:00Z"
        self.assertEqual(governance.review_report(case)["review_coverage"]["status"], "unresolved")

    def test_run_window_identifies_submission_without_bypassing_validation(self):
        case = self.later[141]
        selected = case["reviews"][0]
        other = dict(selected, id=selected["id"] + 1, url="wrong")
        case["reviews"].insert(0, other)
        run = case["rabbit_checks"][0]
        run.update(started_at="2026-12-20T17:00:00Z", completed_at="2026-12-20T17:02:00Z")
        selected["submitted_at"] = "2026-12-20T17:01:00Z"
        self.assertEqual(governance.review_report(case)["review_coverage"]["status"], "unresolved")
        other["submitted_at"] = "2026-12-20T16:59:00Z"
        result = governance.review_report(case)["review_coverage"]
        self.assertEqual(result["status"], "covered")
        self.assertEqual(result["reviews"]["coderabbit"]["submission"], selected["url"])
        for key, invalid in (("url", "wrong"), ("body", "missing envelope")):
            original = selected[key]
            selected[key] = invalid
            self.assertEqual(governance.review_report(case)["review_coverage"]["status"], "unresolved")
            selected[key] = original
        other["submitted_at"] = selected["submitted_at"]
        self.assertEqual(governance.review_report(case)["review_coverage"]["status"], "unresolved")

    def test_status_phrases_in_review_prose_are_not_notices(self):
        case = self.later[141]
        comment = case["comments"][1]
        comment["body"] += ("\nThe docs quote 'review skipped', 'review in progress', 'review failed', "
                            "'rate limited by coderabbit.ai', and 'included review limit'.")
        result = governance.review_report(case)["review_coverage"]
        self.assertEqual(result["status"], "covered")
        self.assertEqual(result["reviews"]["coderabbit"]["submission"], case["reviews"][0]["url"])
        case["rabbit_checks"] = []
        self.assertEqual(governance.review_report(case)["review_coverage"]["status"], "unresolved")

    def test_dedicated_status_notices_cannot_establish_coverage(self):
        case = self.later[141]
        comment = case["comments"][1]
        envelope, body = comment["body"].split("\n", 1)
        for notice, outcome in (
            ("> ## Review skipped", "skipped"),
            ("> ## Review in progress", "pending"),
            ("> ## Review failed", "failed"),
            ("<!-- This is an auto-generated comment: rate limited by coderabbit.ai -->", "limited"),
        ):
            with self.subTest(outcome=outcome):
                comment["body"] = f"{envelope}\n{notice}\n{body}"
                result = governance.review_report(case)["review_coverage"]
                self.assertEqual(result["status"], "unresolved")
                self.assertEqual(result["reviews"]["coderabbit"]["outcome"], outcome)

    def test_pause_overrides_retained_marker_without_checks(self):
        case = self.cases[139]
        del case["rabbit_checks"]
        comment = case["comments"][0]
        comment["body"] = comment["body"].replace(
            "<!-- This is an auto-generated comment: review paused by coderabbit.ai -->", "")
        result = governance.review_report(case)["review_coverage"]
        self.assertEqual(result["status"], "unresolved")
        self.assertEqual(result["reviews"]["coderabbit"]["outcome"], "paused")
        self.assertEqual(len(result["reviews"]["coderabbit"]["limit_notices"]), 2)

    def test_142_skip_drops_previous_coverage_even_with_resolved_threads(self):
        case = self.later[142]
        self.assertEqual(case["head"], "954a7677d428018786a0f70fb09de7d8637b1a15")
        previous = self.cases[142]
        self.assertEqual(governance.review_report(previous)["review_coverage"]["status"], "covered")
        case["reviews"].extend(previous["reviews"])
        report = governance.review_report(case)
        self.assertEqual(report["review_coverage"]["status"], "unresolved")
        self.assertEqual(report["review_coverage"]["reviews"]["coderabbit"]["outcome"], "skipped")
        self.assertEqual(report["review_coverage"]["reviews"]["codex"]["outcome"], "completed")
        self.assertEqual(report["blocking_findings"], "unknown")
        self.assertEqual(report["maintainer_approval"], "none")
        self.assertEqual(report["ci"], "pending")

    def test_all_seven(self):
        expected = {
            130: ("passed", "completed", "paused", "unverified"),
            135: ("passed", "failed", "skipped", "unverified"),
            136: ("passed", "failed", "skipped", "unknown"),
            138: ("failed", "completed", "skipped", "open"),
            139: ("passed", "completed", "paused", "unknown"),
            141: ("pending", "completed", "completed", "unknown"),
            142: ("pending", "completed", "completed", "open"),
        }
        self.assertEqual(self.cases.keys(), expected.keys())
        for number, outcomes in expected.items():
            with self.subTest(pr=number):
                self.check_case(number, outcomes)

    def check_case(self, number, expected):
        report = governance.review_report(self.cases[number])
        coverage = report["review_coverage"]
        reviews = coverage["reviews"]
        self.assertEqual((report["ci"], reviews["codex"]["outcome"],
                          reviews["coderabbit"]["outcome"], report["blocking_findings"]), expected)
        self.assertEqual(coverage["status"], "covered" if number in (141, 142) else "unresolved")
        self.assertEqual(report["maintainer_approval"], "none")
        self.assertNotIn("merge", report)

    def test_stale_failure_and_limit_both_survive(self):
        row = governance.review_report(self.cases[136])["review_coverage"]["reviews"]["codex"]
        self.assertEqual(row["revision"], "stale")
        self.assertEqual(len(row["limit_notices"]), 1)

    def test_change_request_is_independent_of_review_completion(self):
        case = self.cases[141]
        case["blocking_findings"] = dict(head=case["head"], status="clear")
        request = dict(state="CHANGES_REQUESTED", commit_id=case["head"],
                       user={"type": "User", "login": "reviewer"})
        case["reviews"].append(request)
        report = governance.review_report(case)
        self.assertEqual(report["review_coverage"]["status"], "covered")
        self.assertEqual(report["blocking_findings"], "open")
        self.assertEqual(report["maintainer_approval"], "none")
        request["state"] = "DISMISSED"
        self.assertEqual(governance.review_report(case)["blocking_findings"], "clear")

    def test_only_same_reviewer_and_commit_can_supersede_request(self):
        case = self.cases[141]
        case["blocking_findings"] = dict(head=case["head"], status="clear")
        request = dict(state="CHANGES_REQUESTED", commit_id=case["head"],
                       user=dict(id=1, type="User", login="reviewer"))
        approval = dict(request, state="APPROVED")
        for row, expected in (
            (request, "open"), (dict(approval, commit_id="a" * 40), "open"),
            (dict(approval, user=dict(id=2, type="User", login="other")), "open"),
            (dict(request, state="COMMENTED"), "open"), (approval, "clear"), (request, "open"),
        ):
            case["reviews"].append(row)
            report = governance.review_report(case)
            self.assertEqual(report["blocking_findings"], expected)
            self.assertNotEqual(report["maintainer_approval"], "approved")

    def test_push_does_not_dismiss_an_outstanding_request(self):
        case = self.cases[141]
        case["blocking_findings"] = dict(head=case["head"], status="clear")
        reviewer = dict(id=7, type="User", login="reviewer")
        request = dict(state="CHANGES_REQUESTED", commit_id="a" * 40, user=reviewer)
        case["reviews"].append(request)
        self.assertEqual(governance.review_report(case)["blocking_findings"], "open")
        case["reviews"].append(dict(request, state="APPROVED", commit_id=case["head"]))
        report = governance.review_report(case)
        self.assertEqual(report["blocking_findings"], "clear")
        self.assertEqual(report["maintainer_approval"], "unverified")

    def test_clearance_requires_complete_current_thread_counts(self):
        case = self.cases[141]
        head = case["head"]
        case["blocking_findings"] = dict(head=head, status="clear")
        del case["threads"]
        self.assertEqual(governance.review_report(case)["blocking_findings"], "unknown")
        for record in (None, [], {}, dict(head=head, open=0), dict(head=head, total=1),
                       dict(open=0, total=1), dict(head=head, open=False, total=1),
                       dict(head=head, open=0, total="1"), dict(head=head, open=-1, total=0),
                       dict(head=head, open=2, total=1)):
            case["threads"] = record
            self.assertEqual(governance.review_report(case)["blocking_findings"], "unknown")
        case["threads"] = dict(head="a" * 40, open=0, total=0)
        self.assertEqual(governance.review_report(case)["blocking_findings"], "stale")

    def test_pending_run_cannot_reuse_coverage(self):
        case = self.cases[141]
        case["rabbit_checks"][0].update(status="in_progress", conclusion=None)
        self.assertEqual(governance.review_report(case)["review_coverage"]["status"], "unresolved")

    def test_matching_submission_required_without_range(self):
        for change in ({"commit_id": "a" * 40}, {"state": "DISMISSED"}, {"url": "wrong"},
                       {"user": {"login": "coderabbitai[bot]", "id": 42, "type": "Bot"}}):
            case = self.cases[141]
            original = case["reviews"][0]
            case["reviews"][0] = dict(original, **change)
            self.assertEqual(governance.review_report(case)["review_coverage"]["status"], "unresolved")
            case["reviews"][0] = original

    def test_green_run_and_comment_without_marker_are_insufficient(self):
        case = self.cases[142]
        case["comments"][0]["body"] = "<!-- coderabbit-ai-generated:v1 -->\nLow risk"
        self.assertEqual(governance.review_report(case)["review_coverage"]["status"], "unresolved")

    def test_open_threads_override_clearance_without_changing_completion(self):
        case = self.cases[141]
        case["blocking_findings"] = dict(head=case["head"], status="clear")
        case["threads"]["open"] = 2
        report = governance.review_report(case)
        self.assertEqual(report["review_coverage"]["status"], "covered")
        self.assertEqual(report["blocking_findings"], "open")
        case["threads"]["open"] = 0
        self.assertEqual(governance.review_report(case)["blocking_findings"], "clear")
