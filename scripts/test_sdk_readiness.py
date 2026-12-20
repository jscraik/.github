"""Offline publication and revocation tests."""
import json
import unittest
from unittest.mock import patch

import publish_sdk_readiness as pub
import hosted_bot_reviews as bots

S = {"pr": 243, "repo": pub.gate.REPO, "head": "b" * 40, "base": "a" * 40, "merge": pub.MERGE}
GRANT = pub.gate.authorization(S)


class Providers(unittest.TestCase):
    def test_security_scope(self):
        lane = {"status": "completed", "commit_sha": S["head"], "has_any_findings": False,
                "has_unresolved_findings": False}
        state = {"code_review": lane, "security_review": dict(lane, has_any_findings=None,
                                                              has_unresolved_findings=None)}
        security = {"headSha": S["head"], "status": "completed", "repository": S["repo"],
                    "pullRequestNumber": S["pr"], "mergeGateEnabled": False}

        def summary():
            return ("<!-- codex-review-state:v1 " + json.dumps(state) + " -->\n"
                    "<!-- codex-security-review:v1 " + json.dumps(security) + " -->")
        bots.codex_state(S, summary())
        for key, value in (("mergeGateEnabled", True), ("headSha", S["base"]), ("pullRequestNumber", 2)):
            with patch.dict(security, {key: value}):
                self.assertRaises(ValueError, bots.codex_state, S, summary())
        with patch.dict(lane, {"has_any_findings": True}):
            self.assertRaises(ValueError, bots.codex_state, S, summary())

    def test_receipt_envelope(self):
        body = ("<!-- codex-review-receipt:v1 -->\n\nCodex Review: Didn't find any major issues. Delightful!\n\n"
                f"**Reviewed commit:** `{S['head'][:10]}`\n\n" + bots.CODEX_FOOTER)
        row = {"body": body, "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z"}
        bots.codex_receipt(S, row)
        for marker in ("<details>", "</details>", "\n\n"):
            changed = body.replace(marker, "Findings remain" + marker)
            self.assertRaises(ValueError, bots.codex_receipt, S, dict(row, body=changed))

    def test_rabbit(self):
        now = "2026-01-01T00:00:00Z"
        row = {"id": 22, "name": "CodeRabbit", "app": {"id": 347564, "slug": "coderabbitai"},
               "head_sha": S["head"], "status": "completed", "conclusion": "success", "started_at": now,
               "completed_at": now, "output": {"title": "Finished", "summary": "Result: Success - Review completed\n"}}
        bots.rabbit_check(S, [row], {"updated_at": now})
        for change in ({"app": {"id": 3}}, {"head_sha": S["base"]}, {"conclusion": "failure"}):
            self.assertRaises(ValueError, bots.rabbit_check, S, [dict(row, **change)], {"updated_at": now})
        self.assertRaises(ValueError, bots.rabbit_check, S, [row, row], {"updated_at": now})

    def test_identity(self):
        row = {"id": 10, "user": {"login": bots.CODEX, "type": "Bot", "id": bots.ACTORS[bots.CODEX]}}
        bots.actor(row, bots.CODEX)
        for change in ({"id": 9}, {"type": "User"}):
            with patch.dict(row["user"], change):
                self.assertRaises(ValueError, bots.actor, row, bots.CODEX)


class Publisher(unittest.TestCase):
    def test_bypass_audit_required_for_redacted_rules(self):
        rule = {"id": 30025738, "enforcement": "active", "updated_at": "2026-12-20T05:38:50.867+00:00",
                "conditions": {"ref_name": {"include": ["refs/heads/" + pub.gate.BASE], "exclude": []}},
                "rules": []}
        branch = [{"ruleset_id": rule["id"]}]
        with patch.object(pub.live, "get") as get, patch.object(pub.live, "protection"):
            get.side_effect = lambda path: branch if path.startswith("rules/branches/") else rule
            for revision in (None, "", "stale"):
                self.assertRaises(ValueError, pub.live.ruleset, audited_revision=revision)
            self.assertEqual(pub.live.ruleset(audited_revision=rule["updated_at"]), rule["id"])
            for change in ({"bypass_actors": [{}]}, {"enforcement": "disabled"}, {"id": 1}):
                with patch.dict(rule, change):
                    self.assertRaises(ValueError, pub.live.ruleset, audited_revision=rule["updated_at"])
            rule["bypass_actors"] = []
            self.assertEqual(pub.live.ruleset(), rule["id"])

    def test_failed_audit_revokes_instead_of_publishing(self):
        row = {"app": {"id": pub.gate.APP}, "head_sha": pub.MERGE, "conclusion": "success", "id": 7}
        with (patch.dict(pub.os.environ, {"AUDIT_REVISION": "", "GITHUB_EVENT_NAME": "workflow_dispatch"}),
              patch.object(pub.live, "check_runs", return_value=[row]), patch.object(pub.live, "current", return_value=S),
              patch.object(pub, "only_check"), patch.object(pub, "complete") as complete,
              patch.object(pub, "publish") as publish):
            row.update(output={"summary": "{}"}, external_id=pub.gate.digest({}))
            with patch.object(pub.live, "ruleset", side_effect=ValueError("missing audit")) as rule:
                self.assertRaises(ValueError, pub.main)
                rule.assert_called_once_with(audited_revision="")
            complete.assert_called_once_with(row, "failure", {"pr": 243, "result": "revoked"})
            publish.assert_not_called()

    def test_status_reader_is_separate(self):
        with (patch.dict(pub.os.environ, {"GH_TOKEN": "app", "SDK_STATUS_TOKEN": "reader"}, clear=True),
              patch.object(pub.live.subprocess, "run") as run):
            run.return_value.stdout = b'{"check_runs":[],"statuses":[],"total_count":0}'
            self.assertEqual(pub.live.runs(pub.MERGE), [])
            self.assertEqual([c.kwargs["env"] for c in run.call_args_list], [{"GH_TOKEN": "app"}, {"GH_TOKEN": "reader"}])

    def test_provider_evidence_before_comment_verdict(self):
        providers = {bots.CODEX: {"receipt": 1}, bots.RABBIT: {"check": 2}}
        review = {"state": "COMMENTED", "commit_id": S["head"], "body": "",
                  "user": {"type": "Bot", "login": bots.CODEX}}
        self.assertEqual(pub.gate.clearance([review], S["head"], providers), providers)
        for change in ({"body": "Findings remain"}, {"state": "CHANGES_REQUESTED"}):
            self.assertRaises(ValueError, pub.gate.clearance, [dict(review, **change)], S["head"], providers)
        dismissed = dict(review, state="DISMISSED")
        self.assertNotIn(bots.CODEX, pub.gate.clearance([dismissed], S["head"], providers))

    def test_abandoned_check(self):
        row = {"status": "in_progress", "conclusion": None, "started_at": "2000-01-01T00:00:00Z"}
        self.assertTrue(pub.retryable(row))
        self.assertFalse(pub.retryable(dict(row, started_at="2099-01-01T00:00:00Z")))
        self.assertFalse(pub.retryable(dict(row, status="queued")))

    def test_historical_comment_is_neither_clearance_nor_an_active_request(self):
        review = {"state": "COMMENTED", "commit_id": S["base"], "body": "Prior feedback",
                  "user": {"type": "Bot", "login": bots.CODEX}}
        self.assertEqual(pub.gate.clearance([review], S["head"]), {})
        self.assertRaises(ValueError, pub.gate.clearance, [dict(review, commit_id=S["head"])], S["head"])

    def test_effective_review(self):
        request = {"user": {"login": "reader", "id": 1}, "state": "CHANGES_REQUESTED"}
        approval = dict(request, state="APPROVED")
        for later in (dict(request, state="COMMENTED"), dict(request, state="DISMISSED"),
                      dict(approval, user={"login": "other", "id": 2})):
            self.assertRaises(ValueError, pub.gate.clearance, [request, later], S["head"])
        self.assertEqual(pub.gate.clearance([request, approval], S["head"]), {})
        self.assertRaises(ValueError, pub.gate.clearance, [approval, request], S["head"])

    def test_retry_only_own_failed_check(self):
        row = {"name": pub.gate.CHECK, "app": {"id": pub.gate.APP}, "id": 7,
               "head_sha": pub.MERGE, "status": "completed", "conclusion": "failure"}
        with (patch.object(pub, "live") as live, patch.object(pub, "write") as write,
              patch.object(pub, "complete") as done):
            live.current.return_value = S
            live.evidence.return_value = {"run": "28"}
            for conflict in ([row, row], [dict(row, app={"id": 1})], [dict(row, status="in_progress")],
                             [dict(row, conclusion="success")], [dict(row, head_sha=S["head"])]):
                live.runs.side_effect = [[], conflict]
                self.assertRaises(ValueError, pub.publish, 243, GRANT, "28")
            done.assert_not_called()
            live.runs.side_effect = [[], [row], [row], []]
            pub.publish(243, GRANT, "28")
            done.assert_called_once_with(row, "success", {"run": "28"})
            write.assert_not_called()

    def test_dispatch(self):
        env = {"GITHUB_REPOSITORY": "jscraik/.github", "GITHUB_REF": "refs/heads/main", "GITHUB_ACTOR": "jscraik",
               "GITHUB_TRIGGERING_ACTOR": "jscraik", "GITHUB_EVENT_NAME": "workflow_dispatch", "PR": "243",
               "GITHUB_RUN_ID": "27", "GITHUB_RUN_ATTEMPT": "1", "APP_ID": str(pub.gate.APP), "GRANT": GRANT}
        self.assertEqual(pub.dispatch(env), (243, GRANT, "27"))
        for key in env.keys() - {"PR", "GRANT", "GITHUB_RUN_ID"}:
            self.assertRaises(ValueError, pub.dispatch, dict(env, **{key: "2"}))

    def test_dispatch_binding(self):
        with patch.object(pub, "live") as live, patch.object(pub, "write") as write:
            live.current.return_value = S
            self.assertRaises(ValueError, pub.publish, 1, GRANT, "27")
            self.assertRaises(ValueError, pub.publish, 243, "", "27")
            live.runs.return_value = [{}]
            self.assertRaises(ValueError, pub.publish, 243, GRANT, "27")
            write.assert_not_called()

    def test_publish_and_drift(self):
        with (patch.object(pub, "live") as live, patch.object(pub, "write") as write,
              patch.object(pub, "complete") as done):
            write.return_value = {"head_sha": S["merge"], "id": 7, "app": {"id": pub.gate.APP}}
            live.runs.side_effect = [[], [], [write.return_value], []] * 2
            live.current.return_value = S
            live.evidence.return_value = {"result": "pass"}
            pub.publish(243, GRANT, "27")
            self.assertEqual(done.call_args.args[1], "success")
            live.current.side_effect = [S, dict(S, base="d" * 40)]
            self.assertRaises(ValueError, pub.publish, 243, GRANT, "27")
            self.assertEqual(done.call_args.args[1], "failure")

    def test_revocation(self):
        proof = {"run": "27"}
        row = {"external_id": pub.gate.digest(proof), "output": {"summary": pub.json.dumps(proof)}}
        with patch.object(pub, "live") as live, patch.object(pub, "complete") as done:
            live.evidence.side_effect = ValueError("dismissal")
            live.current.return_value = S
            row.update(id=7, app={"id": pub.gate.APP})
            live.runs.side_effect = [[row], []]
            self.assertRaises(ValueError, pub.revalidate, row)
            self.assertEqual(done.call_args.args[1], "failure")

    def test_original_check_revoked_when_merge_disappears(self):
        row = {"app": {"id": pub.gate.APP}, "head_sha": pub.MERGE, "conclusion": "success", "id": 7}
        with patch.object(pub, "live") as live, patch.object(pub, "complete") as done:
            live.check_runs.return_value = [row]
            live.current.side_effect = ValueError("missing test merge")
            self.assertRaises(ValueError, pub.reconcile)
            live.check_runs.assert_called_once_with(pub.MERGE)
            self.assertEqual(done.call_args.args[1], "failure")

    def test_conflicting_commit_status_revokes_success(self):
        row = {"app": {"id": pub.gate.APP}, "head_sha": pub.MERGE, "conclusion": "success", "id": 7}
        with patch.object(pub, "live") as live, patch.object(pub, "complete") as done:
            live.check_runs.return_value = [row]
            live.current.return_value = S
            live.runs.side_effect = ValueError("ambiguous status")
            self.assertRaises(ValueError, pub.reconcile)
            self.assertEqual(done.call_args.args[1], "failure")

    def test_real_policy(self):
        report = pub.gate.assessment(S, {}, {"docs/readiness-probe.md": ("100644", S["head"])}, [],
                                     {"nodes": [], "pageInfo": {"hasNextPage": False}})
        self.assertEqual(report, {"reviews": {}, "risk": "high", "required": 2})
        self.assertTrue(GRANT.startswith("publish check only "))
