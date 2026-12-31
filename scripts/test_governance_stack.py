"""Offline acceptance of stack identity, expiry, publication and refresh."""

import json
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
        env = patch.dict(os.environ, GITHUB_RUN_NUMBER="1")
        env.start()
        self.addCleanup(env.stop)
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
            stack_audit.collect(PROJECT, proofs, APP)
            self.assertEqual(scan.call_count, 2)
        self.assertEqual(proofs, {gate.binding(PROJECT, self.lower): self.expiry})

    def test_private_standalone_audit_only(self):
        private = dict(PROJECT, private=True)
        for pulls, protected, expected in [([self.lower], True, 1), ([self.lower], False, 0),
                                           (self.pulls, True, 0)]:
            proofs = {}
            with patch.object(pub, "pages", side_effect=[pulls, []]), patch.object(
                    pub, "api", return_value=self.lower), patch.object(
                    stack_audit, "protected_default", return_value=protected), patch.object(
                    stack_audit, "audit", return_value=self.expiry) as audit:
                stack_audit.collect(private, proofs, APP)
                self.assertEqual(audit.call_count, expected)
                self.assertEqual(len(proofs), expected)

    def test_private_credentials_stop_at_fetch(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, GH_TOKEN="test-value"), patch.object(
                stack_audit.subprocess, "run") as run, patch.object(stack_audit.subprocess, "Popen") as spawn:
            spawn.return_value.wait.side_effect = [0, 1]
            with self.assertRaises(ValueError):
                stack_audit.audit(dict(PROJECT, private=True), self.lower, Path(tmp))
            fetch, worker = spawn.call_args_list
            self.assertTrue(fetch.kwargs["start_new_session"])
            self.assertEqual(fetch.kwargs["env"]["GH_TOKEN"], "test-value")
            self.assertNotIn("test-value", str(fetch.args))
            self.assertNotIn("test-value", str(run.call_args.args))
            self.assertNotIn("GH_TOKEN", spawn.call_args.kwargs["env"])
            self.assertEqual(spawn.call_args.args[0][-1], "--prefetched")
            self.assertEqual(spawn.call_args.kwargs["stderr"], stack_audit.subprocess.DEVNULL)
            with self.assertRaises(ValueError):
                stack_audit.fetch_private("o/../other", "a"*40, "b"*40, Path(tmp), {})

    def test_private_fetch_reaps_group_on_alarm_or_timeout(self):
        import subprocess
        for failure in (stack_audit.BudgetExpired(), subprocess.TimeoutExpired("git", 90)):
            with patch.dict(os.environ, GH_TOKEN="test-value"), patch.object(
                    stack_audit.subprocess, "run"), patch.object(
                    stack_audit.subprocess, "Popen") as spawn, patch.object(os, "killpg") as stop:
                child = spawn.return_value
                child.pid = 42
                child.wait.side_effect = [failure, -9]
                with self.assertRaises(type(failure)):
                    stack_audit.fetch_private("o/r", "a"*40, "b"*40, Path("."), {})
                stop.assert_called_once_with(42, stack_audit.signal.SIGKILL)
                self.assertEqual(child.wait.call_count, 2)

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

    def test_failed_withdrawal_does_not_skip_next_pr(self):
        for draft in (True, False):
            with self.subTest(draft=draft):
                self.lower["draft"] = draft
                outcomes = [True] if draft else [ValueError("ambiguous"), True]
                with patch.object(pub, "pages", return_value=self.pulls), patch.object(
                        pub, "invalidate", side_effect=ValueError("withdrawal failed")), patch.object(
                        pub, "evaluate", side_effect=outcomes) as evaluate, patch.object(
                        pub, "confirmed", return_value=True):
                    results = list(pub.inspect_project(PROJECT, {"test": 1}, APP))
                self.assertIs(results[0], False)
                self.assertTrue(results[1])
                self.assertEqual(evaluate.call_args.args[1], self.upper)

    def test_candidate_limits_precede_online_work(self):
        from types import SimpleNamespace
        lock = SimpleNamespace(packages=range(stack_audit.MAX_PACKAGES + 1), local=[])
        with patch.object(stack_audit, "git", return_value=b"1") as size, patch.object(
                stack_audit, "declared_locks", return_value=["a", "b"]) as names, patch.object(
                stack_audit, "read_lock", return_value=lock) as read:
            with self.assertRaises(ValueError):
                stack_audit.limited_locks(None, "head")
            read.reset_mock()
            size.side_effect = [b"1", stack_audit.MAX_BYTES, 1]
            with self.assertRaises(ValueError):
                stack_audit.limited_locks(None, "head")
            size.side_effect = None
            names.return_value = ["lock"] * (stack_audit.MAX_LOCKS + 1)
            with self.assertRaises(ValueError):
                stack_audit.limited_locks(None, "head")
            read.assert_not_called()

    def test_timeout_stops_worker_and_keeps_previous_proof(self):
        import subprocess
        with patch.object(pub, "pages", return_value=self.pulls), patch.object(
                pub, "api", return_value=self.lower), patch.object(
                stack_audit.subprocess, "Popen") as spawn, patch.object(os, "killpg") as stop:
            child = spawn.return_value
            child.pid = 123
            child.wait.side_effect = [subprocess.TimeoutExpired("worker", 1), -9]
            child.poll.return_value = None
            with self.assertRaises(subprocess.TimeoutExpired):
                stack_audit.audit(PROJECT, self.lower, Path("."))
            stop.assert_called_once_with(123, stack_audit.signal.SIGKILL)
            self.assertTrue(spawn.call_args.kwargs["start_new_session"])
            proofs = {}
            with patch.object(stack_audit, "audit", side_effect=[self.expiry, ValueError("blocked")]):
                stack_audit.collect(PROJECT, proofs, APP)
            self.assertEqual(proofs, {gate.binding(PROJECT, self.lower): self.expiry})

    def test_inventory_and_attempt_limits(self):
        with patch.object(pub, "api", return_value=self.pulls):
            with self.assertRaises(ValueError):
                pub.pages("pulls", limit=1)
        with patch.object(stack_audit, "MAX_CANDIDATES", 1), patch.object(
                pub, "pages", return_value=self.pulls[::-1]), patch.object(
                stack_audit, "audit", side_effect=ValueError("blocked")) as audit:
            stack_audit.collect(PROJECT, {}, APP)
            audit.assert_called_once()
            self.assertEqual(audit.call_args.args[1], self.lower)

    def test_repo_and_total_deadlines_keep_completed_output(self):
        import json
        import tempfile
        projects = {"1": dict(PROJECT, private=True), "2": PROJECT, "3": PROJECT, "4": PROJECT}

        def collect(project, proofs, app):
            if project["private"]:
                return
            if not proofs:
                proofs["first"] = self.expiry
                raise stack_audit.BudgetExpired
            proofs["second"] = self.expiry

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "out"
            with patch.dict(os.environ, GITHUB_OUTPUT=str(path), ROLLOUT="enabled"), patch.object(
                    pub, "contract", return_value=("1", APP, projects)), patch.object(
                    pub, "inventory", return_value=projects), patch.object(
                    stack_audit, "collect", side_effect=collect) as call, patch.object(
                    stack_audit.time, "monotonic", side_effect=[0, 0, 10, 20, stack_audit.JOB_SECONDS]):
                stack_audit.main()
            self.assertEqual(call.call_count, 3)
            self.assertEqual(json.loads(path.read_text().removeprefix("verified=")),
                             {"first": self.expiry, "second": self.expiry})

    def check_run(self, p, expiry=None):
        key = gate.binding(PROJECT, p)
        return dict(name="governance/osv", app={"id": APP}, status="completed",
                    head_sha=p["head"]["sha"], conclusion="success",
                    external_id=f"osv1:{key}:{expiry or self.expiry}")

    def test_standalone_protected_default(self):
        def protected(rows, contexts=()):
            branch = {"protection": {"required_status_checks": {"contexts": contexts}}}
            return gate.protected_default(PROJECT, "repos/owner/sample", [self.lower],
                                          lambda _: rows, lambda _: branch)
        self.assertTrue(protected([], ["governance/osv"]))
        self.assertFalse(protected([]))
        self.assertTrue(protected([{"type": "required_status_checks", "parameters": {
            "required_status_checks": [{"context": "governance/osv"}]}}]))
        self.assertTrue(protected([{"type": "required_status_checks"}]))

    def test_routing_depends_on_topology(self):
        sample = Path(__file__).with_name("historical-review-audit.json")
        for name in ("owner/project", json.loads(sample.read_text())[0]["repository"]):
            project = dict(PROJECT, full_name=name)
            self.assertFalse(gate.required(project, self.lower, [self.lower]))
            self.assertTrue(gate.required(project, self.lower, self.pulls))
            self.assertTrue(gate.required(project, self.upper, self.pulls))
            self.assertTrue(gate.required(project, self.upper, [self.upper]))

    def test_rotate_past_failed_candidates_and_skip_drafts(self):
        project = PROJECT
        pulls = [layer(i, str(i), hex(i)[2:], "main", "a") for i in range(1, 9)]
        # Each root has a draft child. The root needs proof but the draft is skipped.
        for root in pulls.copy():
            child = layer(10 + root["number"], "child-" + root["head"]["ref"],
                          hex(root["number"] + 8)[2:], root["head"]["ref"], root["head"]["sha"][0])
            child["draft"] = True
            pulls.append(child)
        pulls[0]["draft"] = True
        seen = set()
        def fail(_, p, folder):
            seen.add(p["number"])
            raise ValueError("unavailable")
        with patch.object(pub, "pages", side_effect=lambda path, *a, **kw: pulls if "/pulls?" in path else []), patch.object(
                stack_audit, "audit", side_effect=fail):
            stack_audit.collect(project, {}, APP)
            self.assertEqual(seen, set(range(2, 8)))
            os.environ["GITHUB_RUN_NUMBER"] = "2"
            stack_audit.collect(project, {}, APP)
        self.assertEqual(seen, set(range(2, 9)))

    def test_seven_layers_complete_across_bounded_runs(self):
        pulls = [layer(i, str(i), str(i), str(i-1) if i > 1 else "main",
                       str(i-1) if i > 1 else "a") for i in range(1, 8)]
        cached = {}
        expiry = int(datetime.now(timezone.utc).timestamp()) + 900
        def pages(path, *args, **kwargs):
            if "/pulls?" in path:
                return pulls
            return cached.get(path.split("/commits/")[1][:40], [])
        with patch.object(pub, "pages", side_effect=pages), patch.object(
                pub, "api", side_effect=lambda path: pulls[int(path.split("/")[-1])-1]), patch.object(
                stack_audit, "audit", return_value=expiry) as scan:
            first = {}
            stack_audit.collect(PROJECT, first, APP)
            self.assertEqual(len(first), 6)
            for p in pulls[:-1]:
                self.assertIsNotNone(gate.proof(PROJECT, p, pulls, first))
                cached[p["head"]["sha"]] = [self.check_run(p, expiry)]
            os.environ["GITHUB_RUN_NUMBER"] = "2"
            second = {}
            stack_audit.collect(PROJECT, second, APP)
            self.assertEqual(scan.call_count, 7)
            self.assertTrue(gate.proof(PROJECT, pulls[-1], pulls, second).endswith(str(expiry)))

    def test_reuse_requires_exact_success_and_preserves_expiry(self):
        row = self.check_run(self.upper)
        args = (row["head_sha"], gate.binding(PROJECT, self.upper), APP, NOW)
        self.assertEqual(gate.prior_expiry([row], *args), self.expiry)
        for change in (dict(head_sha="f"*40), dict(app={"id": APP+1}), dict(status="queued"),
                       dict(conclusion="failure"), dict(external_id="invalid"),
                       dict(external_id=self.check_run(self.lower)["external_id"])):
            self.assertIsNone(gate.prior_expiry([row | change], *args))
        self.assertIsNone(gate.prior_expiry([row, row], *args))

    def test_workflow_filter_covers_governance_inputs(self):
        workflow = Path(__file__).resolve().parents[1]/".github/workflows/audit-regressions.yml"
        for name in ("governance.yml", "governance-owner.yml", "stack-merge.yml"):
            self.assertIn("      - .github/workflows/" + name, workflow.read_text().split("permissions:")[0])
        self.assertIn("      - scripts/governance.py", workflow.read_text().split("permissions:")[0])

    def test_only_separate_app_can_update_and_cannot_skip_required_checks(self):
        import governance
        with self.assertRaises(ValueError):
            governance.stack_rules(APP, ["main"], APP)
        plans = governance.stack_rules(APP, ["main"], APP + 1)
        self.assertEqual(plans["authority"]["rules"], [{"type": "update"}])
        self.assertEqual(plans["authority"]["bypass_actors"], [
            dict(actor_type="Integration", actor_id=APP+1, bypass_mode="pull_request")])
        self.assertEqual(plans["checks"]["bypass_actors"], [])

    def test_recheck_chain_at_merge_even_if_green(self):
        import stack_merge
        args = (PROJECT, 2, "first", "b"*40, "c"*40, APP, NOW)
        live = dict(self.upper, mergeable=True, mergeable_state="clean", state="open")
        self.upper.update(live)
        rules = [dict(type="update"), dict(type="required_status_checks", parameters=dict(
            strict_required_status_checks_policy=True, required_status_checks=[
                dict(context=c, integration_id=APP) for c in ("governance/ci", "governance/osv")]))]
        for ttl, moved, guarded in [(0, False, True), (120, False, True), (600, True, True),
                                   (600, False, False), (600, False, True)]:
            with self.subTest(ttl=ttl, moved=moved, guarded=guarded):
                ancestor = self.check_run(self.lower, int(NOW.timestamp()) + ttl)
                child = self.check_run(self.upper, self.expiry + 600)
                current = [self.lower, layer(2, "second", "e", "first", "b")] if moved else self.pulls
                with patch.object(pub, "pages", side_effect=[
                        rules if guarded else rules[1:], self.pulls, [child], [ancestor], current]), patch.object(
                        pub, "api", side_effect=[live, {"merged": True}]) as api:
                    if ttl > 120 and not moved and guarded:
                        stack_merge.merge(*args)
                        api.assert_called_with("repos/o/r/pulls/2/merge",
                                               {"sha": "c"*40, "merge_method": "squash"}, "PUT")
                    else:
                        with self.assertRaises(ValueError):
                            stack_merge.merge(*args)
                        self.assertFalse(any(len(c.args) > 1 for c in api.call_args_list))

    def test_manual_merge_is_separate_and_opt_in(self):
        path = Path(__file__).resolve().parents[1]/".github/workflows/stack-merge.yml"
        src = path.read_text()
        self.assertIn("  workflow_dispatch:", src)
        self.assertNotIn("  pull_request:", src)
        self.assertIn("vars.STACK_MERGE_ENABLED == 'true'", src)
        self.assertIn("github.ref == 'refs/heads/main'", src)
        self.assertIn("environment: stack-merge", src)
        self.assertIn("repositories: ${{ steps.select.outputs.repository }}", src)
        self.assertLess(src.index("--select"), src.index("create-github-app-token"))

    def test_read_only_job_before_publisher(self):
        for name in ("governance", "governance-owner"):
            source = (Path(__file__).resolve().parents[1]/".github/workflows"/f"{name}.yml").read_text()
            scan, publish = source.split("\n  publish:\n")
            self.assertIn("python3 -B scripts/stack_audit.py", scan)
            self.assertNotIn("permission-checks: write", scan)
            self.assertIn("needs: stack-audit", publish)
            self.assertIn("needs.stack-audit.result == 'success'", publish)
