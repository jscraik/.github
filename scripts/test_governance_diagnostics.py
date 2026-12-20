"""Keep rollout diagnostics distinct and exact-branch observations read-only."""

import io
import json
import subprocess
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

import reconcile_governance as admin
import verify_governance_branch as observer


class RolloutDiagnostics(unittest.TestCase):
    def test_missing_profile_and_missing_proof_are_distinct(self):
        projects = {
            "7": {"id": 7, "private": True, "default_branch": "private-branch"},
            "8": {"id": 8, "private": False, "default_branch": "main"},
            "9": {"id": 9, "private": False, "default_branch": "main"},
        }
        profiles = {"7": {"check": 1}, "9": {"check": 1}}
        out = io.StringIO()
        with patch.dict(admin.os.environ, {"ROLLOUT": "enabled", "MODE": "verify"}), \
                patch.object(admin, "contract", return_value=("7", 42, profiles)), \
                patch.object(admin, "targets", return_value=projects), \
                patch.object(admin, "reconcile",
                             side_effect=[None, None, admin.ReconcileBlocked("missing_current_publisher_proof")]) as check, \
                redirect_stdout(out):
            self.assertEqual(admin.main(), 1)
        self.assertTrue(all(call.args[-1] is False for call in check.call_args_list))
        self.assertNotIn("private-branch", out.getvalue())
        rows = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([row["reason"] for row in rows[:-1]],
                         ["effective_rules_match", "ci_profile_missing", "missing_current_publisher_proof"])
        self.assertEqual(rows[-1], {"verified": 1, "total": 3, "unmapped": 1, "unverified": 1})
        self.assertEqual([row["branch"] for row in rows[:-1]], [None, "main", "main"])

    def test_pilot_failure_is_reported_then_raised(self):
        projects = {"7": {"id": 7, "private": True, "default_branch": "private-branch"}}
        out = io.StringIO()
        with patch.dict(admin.os.environ, {"ROLLOUT": "enabled"}), \
                patch.object(admin, "contract", return_value=("7", 42, {"7": {"check": 1}})), \
                patch.object(admin, "targets", return_value=projects), \
                patch.object(admin, "reconcile", side_effect=admin.ReconcileBlocked("configured_rules_mismatch")), \
                redirect_stdout(out):
            with self.assertRaises(admin.ReconcileBlocked):
                admin.main()
        self.assertEqual(json.loads(out.getvalue()), {
            "repository_id": 7, "branch": None, "status": "unverified",
            "reason": "configured_rules_mismatch"})

    def test_verify_without_ruleset_reports_reason_and_never_creates(self):
        project = {"name": "example", "id": 7, "default_branch": "main"}
        with patch.object(admin, "pages", return_value=[]), patch.object(admin, "api") as api:
            with self.assertRaisesRegex(admin.ReconcileBlocked, "^managed_ruleset_missing$"):
                admin.reconcile(project, 42, {}, False)
        api.assert_not_called()


class ObserveBranch(unittest.TestCase):
    branch = {"name": "docs/live", "protected": False, "commit": {"sha": "a" * 40}}

    def test_get_method_is_explicit(self):
        with patch.object(observer.subprocess, "check_output", return_value=b"[]") as run:
            self.assertEqual(observer.get("repos/owner/repo/rules/branches/docs%2Flive"), [])
        self.assertEqual(run.call_args.args[0][4:6], ["--method", "GET"])

    def test_missing_rules_cannot_be_reported_as_protected(self):
        read = Mock(side_effect=[self.branch, [], self.branch])
        result = observer.inspect("owner/repo", "docs/live", read)
        self.assertIs(result["protected"], False)
        self.assertEqual(result["ruleset_required_checks"], [])
        self.assertEqual([call.args[0] for call in read.call_args_list], [
            "repos/owner/repo/branches/docs%2Flive",
            "repos/owner/repo/rules/branches/docs%2Flive?per_page=100&page=1",
            "repos/owner/repo/branches/docs%2Flive",
        ])

    def test_preserves_check_issuer_and_rule(self):
        rule = {"type": "required_status_checks", "ruleset_id": 2, "parameters": {
            "required_status_checks": [{"context": "verify", "integration_id": 8}]}}
        self.assertEqual(observer.summarise(self.branch, [rule])["ruleset_required_checks"],
                         [{"context": "verify", "app_id": 8, "ruleset_id": 2}])

    def test_report_says_classic_protection_was_not_read(self):
        read = Mock(side_effect=[self.branch, [], self.branch])
        self.assertEqual(observer.inspect("owner/repo", "docs/live", read)["classic_protection"],
                         "not_inspected")

    def test_branch_movement_rejects_observation(self):
        changed = dict(self.branch, commit={"sha": "b" * 40})
        with self.assertRaisesRegex(ValueError, "Branch moved"):
            observer.inspect("owner/repo", "docs/live", Mock(side_effect=[self.branch, [], changed]))

    def test_failed_api_read_cannot_be_treated_as_missing_rules(self):
        read = Mock(side_effect=[self.branch, subprocess.CalledProcessError(1, "gh")])
        with self.assertRaises(subprocess.CalledProcessError):
            observer.inspect("owner/repo", "docs/live", read)

    def test_rules_beyond_one_page_are_all_read(self):
        def rule(n):
            return {"type": "required_status_checks", "ruleset_id": n, "parameters": {
                "required_status_checks": [{"context": f"c{n}", "integration_id": 1}]}}
        pages = [[rule(n) for n in range(100)], [rule(100)]]
        read = Mock(side_effect=[self.branch, *pages, self.branch])
        result = observer.inspect("owner/repo", "docs/live", read)
        self.assertEqual(len(result["ruleset_required_checks"]), 101)
        self.assertTrue(read.call_args_list[2].args[0].endswith("?per_page=100&page=2"))

    def test_unbounded_rule_pages_are_rejected(self):
        read = Mock(return_value=[{}] * 100)
        with self.assertRaisesRegex(ValueError, "Too many"):
            observer.get_pages("repos/owner/repo/rules/branches/x", read)

    def test_non_list_rules_response_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unexpected"):
            observer.get_pages("repos/owner/repo/rules/branches/x", Mock(return_value={}))

    def test_rejects_unsafe_targets(self):
        for repository, branch in [("owner/..", "main"), ("owner", "main"),
                                   ("owner/repo", "refs/heads/main"), ("owner/repo", "")]:
            with self.subTest(repository=repository, branch=branch), self.assertRaises(ValueError):
                observer.inspect(repository, branch, Mock())

    def test_cli_errors_name_the_cause(self):
        cases = [
            (subprocess.CalledProcessError(4, "gh"), "gh exited 4"),
            (subprocess.TimeoutExpired("gh", 30), "timed out"),
            (FileNotFoundError(), "not found"),
            (ValueError("Branch moved during observation"), "Branch moved"),
            (KeyError("commit"), "unexpected GitHub response"),
        ]
        for error, expected in cases:
            err = io.StringIO()
            with self.subTest(expected=expected), \
                    patch.object(observer, "inspect", side_effect=error), \
                    patch.object(observer.sys, "argv", ["verify", "owner/repo", "main"]), \
                    patch.object(observer.sys, "stderr", err), \
                    self.assertRaises(SystemExit) as exit_info:
                observer.main()
            self.assertEqual(exit_info.exception.code, 2)
            self.assertIn(expected, err.getvalue())
