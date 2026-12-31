"""Exercise the publisher and additive rules without credentials or network."""

import json
import unittest
from unittest.mock import patch

import publish_governance as pub
import reconcile_governance as admin
from governance import CHECKS, baseline

HEAD = "a" * 40
APP = 88
PROJECT = {"id": 7, "name": "example", "default_branch": "main"}
PR = {"head": {"sha": HEAD, "repo": PROJECT}, "base": {"ref": "main", "sha": "b" * 40},
      "draft": False, "number": 1, "state": "open", "title": "fix: example",
      "labels": [{"name": "type: bug"}], "changed_files": 1}


def run(name, app=APP):
    return {"name": name, "app": {"id": app}, "id": 99, "head_sha": HEAD,
            "status": "completed", "conclusion": "success"}


def evidence(head):
    codex = {"code_review": {"commit_sha": head, "status": "completed",
                             "has_any_findings": False, "has_unresolved_findings": False}}
    rabbit = {"sourceCommitId": head, "coveredCommitId": head, "kind": "reviewed"}
    return [
        {"user": {"login": pub.CODEX, "type": "Bot"}, "body":
         "<!-- codex-pull-request-review-summary -->\n<!-- codex-review-state:v1 "
         + json.dumps(codex) + " -->"},
        {"user": {"login": pub.RABBIT, "type": "Bot"}, "body":
         "<!-- coderabbit-ai-generated:v1 -->\n<!-- final_review_risk_coverage:"
         + json.dumps(rabbit) + " -->\nNo actionable comments were generated in the recent review."}]


class Publisher(unittest.TestCase):
    def test_quota_requires_trusted_notice_and_neutral_current_check(self):
        check = dict(run("CodeRabbit", 347564), conclusion="neutral",
                     output={"summary": "Result: Rate limited - Review rate limited\nRun ID: private"},
                     started_at="2026-01-01T12:00:03Z", completed_at="2026-01-01T12:00:03Z")
        check["app"]["slug"] = "coderabbitai"
        notice = {"user": {"login": pub.RABBIT, "type": "Bot"}, "body": (
            "<!-- coderabbit-ai-generated:v1 -->\n"
            "<!-- This is an auto-generated comment: rate limited by coderabbit.ai -->\n"
            "> The included review limit has been reached and private details follow.")}
        notice["updated_at"] = "2026-01-01T12:00:02Z"
        message = pub.rabbit_failure([check], [notice], HEAD)
        self.assertEqual(message, "CodeRabbit review unavailable — included allowance exhausted.")
        self.assertNotIn("allowance", pub.rabbit_failure([check], [notice], "new"))
        self.assertIn("neutral", pub.rabbit_failure([dict(check, output={})], [notice], HEAD))
        for when in ("2026-01-01T11:59:57Z", "2026-01-01T12:00:04Z", None, "invalid"):
            self.assertIn("rate limited", pub.rabbit_failure([check], [dict(notice, updated_at=when)], HEAD))
        for user in ({"type": "User", "login": pub.RABBIT}, {"type": "Bot", "login": "other"}):
            self.assertIn("rate limited", pub.rabbit_failure([check], [dict(notice, user=user)], HEAD))
        self.assertIsNone(pub.rabbit_failure([dict(check, conclusion="success")], [notice], HEAD))

    @patch("publish_governance.pages")
    def test_current_head_still_requires_both_providers(self, pages):
        check = run("CodeRabbit", 347564)
        check["app"]["slug"] = "coderabbitai"
        pages.side_effect = [evidence(HEAD), [], evidence(HEAD), [{"state": "CHANGES_REQUESTED", "commit_id": HEAD}]]
        self.assertIsNone(pub.review_failure("repo", 1, HEAD, [check]))
        self.assertIn("requested changes", pub.review_failure("repo", 1, HEAD, [check]))

    @patch("publish_governance.api")
    def test_refresh_failed_summary_once(self, api):
        old = dict(run("test"), external_id="proof", conclusion="failure",
                   output={"summary": "Missing or failed evidence"})
        reason = "CodeRabbit review unavailable — included allowance exhausted."
        updated = dict(old, output={"summary": reason})
        api.return_value = updated
        for current in (old, updated):
            pub.publish("repo", HEAD, "test", False, APP, [current], "proof", reason)
        api.assert_called_once()
        path, payload, method = api.call_args.args
        self.assertEqual((path, method), ("repo/check-runs/99", "PATCH"))
        self.assertEqual(payload["output"]["summary"], reason)
        self.assertEqual(payload["conclusion"], "failure")

    @patch.dict("os.environ", {"GITHUB_OUTPUT": "", "ROLLOUT": ""})
    @patch("publish_governance.contract", return_value=("7", APP, {"7": {"test": 1}}))
    @patch("publish_governance.inventory", return_value={"7": dict(PROJECT, private=True)})
    @patch("publish_governance.pages", side_effect=[[PR], [], [run(CHECKS[0])], []])
    @patch("publish_governance.api", side_effect=[{"protection": {"required_status_checks": {"contexts": []}}}, PR, OSError("PATCH rejected")])
    def test_failed_revocation_fails_job(self, api, pages, inventory, contract):
        self.assertEqual(pub.main(), 1)
        self.assertEqual(api.call_args.args[-1], "PATCH")

    @patch("publish_governance.publish")
    @patch("publish_governance.api", return_value=PR)
    @patch("publish_governance.pages")
    def test_malformed_summary_revokes_previous_green(self, pages, api, publish):
        rows = evidence(HEAD)
        rows[0]["body"] = rows[0]["body"].replace("{", "!")
        rabbit = run("CodeRabbit", 347564)
        rabbit["app"]["slug"] = "coderabbitai"
        pages.side_effect = [[rabbit, run("test", 1), run(CHECKS[1])], rows, [], [{"filename": "app.py"}]]
        with patch("classify_pr.rules", return_value={}):
            self.assertFalse(pub.evaluate("repo", PR, {"test": 1}, APP, "proof", True))
        self.assertEqual(publish.call_args.args[2:4], (CHECKS[1], False))
        self.assertEqual(publish.call_args.args[-1], "Codex review summary could not be parsed.")

    def test_no_cross_pr_replay(self):
        proof = pub.identity_for(PROJECT, PR, APP, {"test": 1})
        replacement = dict(PR, number=2)
        self.assertNotEqual(proof, pub.identity_for(PROJECT, replacement, APP, {"test": 1}))
        self.assertNotEqual(proof, pub.identity_for(PROJECT, PR, APP, {"other": 1}))

    @patch("publish_governance.confirmed", return_value=True)
    @patch("publish_governance.evaluate", side_effect=[False, True])
    @patch("publish_governance.pages")
    def test_fork_does_not_suppress_local_pr(self, pages, evaluate, confirmed):
        pages.return_value = [dict(PR, head={"sha": "other", "repo": {"id": 3}}), PR]
        results = list(pub.inspect_project(PROJECT, {"test": 1}, APP))
        self.assertEqual([bool(x) for x in results], [False, True])
        self.assertEqual([call.args[-1] for call in evaluate.call_args_list], [False, True])

    def test_reviews_reset(self):
        rows = evidence(HEAD)
        self.assertIsNone(pub.summary_failure(rows, HEAD))
        for invalid in (rows[:1], rows[1:], rows + rows, evidence("old")):
            self.assertIsNotNone(pub.summary_failure(invalid, HEAD))
        rows[0]["user"]["type"] = "User"
        self.assertIn("Codex", pub.summary_failure(rows, HEAD))

    def test_findings_and_partial_coverage(self):
        for index, old, new in [(0, "false", "true"), (1, HEAD, "other"), (1, "reviewed", "skipped")]:
            rows = evidence(HEAD)
            rows[index]["body"] = rows[index]["body"].replace(old, new, 1)
            self.assertIsNotNone(pub.summary_failure(rows, HEAD))

    def test_check_sources(self):
        good = run("test")
        self.assertTrue(pub.successful([good], "test", APP, HEAD))
        bad = [[good, good], [], [run("test", 2)], [dict(good, head_sha="old")]]
        bad.extend([dict(good, conclusion=c)] for c in ("neutral", "skipped", "failure", None))
        for runs in bad:
            self.assertFalse(pub.successful(runs, "test", APP, HEAD))

    @patch("publish_governance.api")
    def test_reuse_and_revoke(self, api):
        prior = dict(run("test"), external_id="proof", output={"summary": "Verified"})
        failed = dict(prior, conclusion="failure", output={"summary": "Failed"})
        pub.publish("repo", HEAD, "test", False, APP, [failed], "proof", "Failed")
        api.assert_not_called()
        api.return_value = failed
        pub.publish("repo", HEAD, "test", False, APP, [prior], "proof", "Failed")
        path, body, method = api.call_args.args
        self.assertEqual((path, method), ("repo/check-runs/99", "PATCH"))
        self.assertNotIn("head_sha", body)

    @patch("publish_governance.api")
    @patch("publish_governance.pages", return_value=[])
    def test_head_changed(self, pages, api):
        api.return_value = dict(PR, head={"sha": "new"})
        with self.assertRaises(ValueError):
            pub.evaluate("repo", PR, {"test": 1}, APP, "proof", True)
        api.assert_called_once_with("repo/pulls/1")

    def test_bindings(self):
        self.assertEqual(pub.bindings_for({"*": {"test": 7}}, "8"), {"test": 7})
        for item in ({}, {"test": APP}, {CHECKS[0]: 1}, {"test": True}):
            with self.assertRaises(ValueError):
                pub.validate(item, APP)

    @patch("publish_governance.api", return_value={"total_count": 23, "repositories": []})
    def test_incomplete_inventory(self, api):
        with self.assertRaises(ValueError):
            pub.inventory()


@patch.dict("os.environ", {"PROOFS": "[]"})
class Rules(unittest.TestCase):
    @patch("reconcile_governance.pages", return_value=[])
    @patch("reconcile_governance.api")
    def test_verify_never_creates(self, api, pages):
        with self.assertRaises(ValueError):
            admin.reconcile(PROJECT, APP, {"test": 1}, False)
        api.assert_not_called()

    @patch("reconcile_governance.pages", side_effect=[[], [PR]])
    @patch("reconcile_governance.api", return_value=dict(PROJECT, allow_squash_merge=True))
    def test_missing_proof(self, api, pages):
        with self.assertRaises(ValueError):
            admin.reconcile(PROJECT, APP, {"test": 1}, True)
        api.assert_called_once_with("repos/jscraik/example")

    @patch("reconcile_governance.pages")
    @patch("reconcile_governance.api")
    def test_create_and_read_back(self, api, pages):
        desired = baseline(APP)
        saved = dict(desired, id=42)
        import os
        os.environ["PROOFS"] = json.dumps([pub.identity_for(PROJECT, PR, APP, {"test": 1})])
        effective = [dict(rule, ruleset_id=42) for rule in saved["rules"]]
        pages.side_effect = [[], [PR], effective]
        api.side_effect = [dict(PROJECT, allow_squash_merge=True), PR, PROJECT, saved, saved, PROJECT]
        admin.reconcile(PROJECT, APP, {"test": 1}, True)
        api.assert_any_call("repos/jscraik/example/rulesets", desired)
        self.assertFalse(admin.rules_match(saved, baseline(APP + 1)))
