"""Offline publication and revocation tests."""
import unittest
from unittest.mock import patch

import publish_sdk_readiness as pub

S = {"pr": 243, "repo": pub.gate.REPO, "head": "b" * 40, "base": "a" * 40, "merge": pub.MERGE}
GRANT = pub.gate.authorization(S)


class Publisher(unittest.TestCase):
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
