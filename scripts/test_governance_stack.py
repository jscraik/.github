"""Offline acceptance of stack identity, expiry, publication and refresh."""

import os
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import publish_governance as pub
import stack_audit
import stack_evidence as gate
from test_governance_rollout import APP, PR, PROJECT

PROJECT = dict(PROJECT, full_name="o/r", private=False)
NOW = datetime(2026, 12, 17, tzinfo=timezone.utc)


def layer(number, branch, head, parent, base):
    return dict(PR, number=number, head=dict(repo=PROJECT, ref=branch, sha=head*40),
                base=dict(ref=parent, sha=base*40))


class Stack(unittest.TestCase):
    def setUp(self):
        self.lower = layer(1, "first", "b", "main", "a")
        self.upper = layer(2, "second", "c", "first", "b")
        self.pulls = [self.lower, self.upper]
        self.expiry = int(NOW.timestamp()) + 120
        self.proofs = {gate.binding(PROJECT, p): self.expiry for p in self.pulls}

    def check(self):
        return gate.proof(PROJECT, self.upper, self.pulls, self.proofs, NOW)

    def test_required_rules(self):
        import governance
        plan = governance.stack_plan(88, ["codex/parent", "main"])
        self.assertEqual(plan["conditions"]["ref_name"]["include"], ["refs/heads/codex/parent", "refs/heads/main"])
        self.assertEqual(plan["rules"][-1]["parameters"]["required_status_checks"],
                         [{"context": name, "integration_id": 88} for name in ("governance/ci", "governance/osv")])
        import subprocess
        with self.assertRaises(subprocess.CalledProcessError):
            governance.stack_plan(88, ["*"])

    def test_draft_parent_and_invalid_expiry(self):
        self.lower["draft"] = True
        self.assertIsNone(self.check())
        self.lower["draft"] = False
        self.proofs[gate.binding(PROJECT, self.lower)] += 86400
        self.assertIsNone(self.check())

    def test_refresh_after_restack(self):
        self.assertTrue(all(gate.required(PROJECT, p, self.pulls) for p in self.pulls))
        before = self.check()
        self.assertTrue(before)
        self.lower["head"]["sha"] = "d"*40
        self.assertIsNone(self.check())
        self.upper["base"]["sha"] = "d"*40
        self.upper["head"]["sha"] = "e"*40
        self.proofs[gate.binding(PROJECT, self.upper)] = self.expiry
        self.assertIsNone(self.check())
        self.proofs[gate.binding(PROJECT, self.lower)] = self.expiry
        self.assertTrue(self.check())
        self.assertNotEqual(before, self.check())

    def test_retarget_and_expiry(self):
        self.lower["base"]["sha"] = "e"*40
        self.assertIsNone(self.check())
        self.proofs[gate.binding(PROJECT, self.lower)] = int(NOW.timestamp())
        self.assertIsNone(self.check())
        self.lower["base"]["ref"] = "second"
        self.lower["base"]["sha"] = "c"*40
        self.assertIsNone(self.check())

    def test_ambiguous_or_foreign_heads(self):
        self.pulls.append(dict(self.upper, number=8))
        self.assertIsNone(self.check())
        self.pulls.pop()
        self.lower["head"]["repo"] = {"id": 77}
        self.assertIsNone(self.check())

    def test_refresh_reads_both_heads_and_discards_moved_pr(self):
        proofs = {}
        with patch.object(pub, "pages", return_value=self.pulls), patch.object(
                pub, "api", side_effect=[self.lower, dict(self.upper, number=77)]), patch.object(
                stack_audit, "audit", return_value=self.expiry) as scan:
            stack_audit.collect(PROJECT, proofs)
            self.assertEqual(scan.call_count, 2)
        self.assertEqual(proofs, {gate.binding(PROJECT, self.lower): self.expiry})

    def test_green_ci_cannot_replace_parent_evidence(self):
        with patch.object(pub, "pages", side_effect=[[], self.pulls]), patch.object(
                pub, "api", return_value=self.upper), patch.object(pub, "ci_success", return_value=True), patch.object(
                pub, "review_failure", return_value=None), patch.object(
                pub, "label_failure", return_value=None), patch.object(pub, "publish") as publish:
            self.assertFalse(pub.evaluate("repo", self.upper, {}, APP, "id", True, stack=(PROJECT, {})))
        self.assertEqual([call.args[2:4] for call in publish.call_args_list[:2]],
                         [("governance/osv", False), ("governance/ci", False)])

    def test_missing_job_output_and_draft(self):
        self.lower["draft"] = True
        with patch.dict(os.environ, STACK_OSV_PROOFS=""), patch.object(pub, "pages", return_value=self.pulls), patch.object(
                pub, "invalidate") as withdraw, patch.object(pub, "evaluate", return_value=False) as evaluate:
            self.assertEqual(list(pub.inspect_project(PROJECT, {"test": 1}, APP)), [None])
            withdraw.assert_called_once()
            self.assertEqual(evaluate.call_args.kwargs["stack"], (PROJECT, {}))

    def test_read_only_job_before_publisher(self):
        for name in ("governance", "governance-owner"):
            source = (Path(__file__).resolve().parents[1]/".github/workflows"/f"{name}.yml").read_text()
            scan, publish = source.split("\n  publish:\n")
            self.assertIn("python3 -B scripts/stack_audit.py", scan)
            self.assertNotIn("permission-checks: write", scan)
            self.assertIn("needs: stack-audit", publish)
            self.assertIn("needs.stack-audit.result == 'success'", publish)
