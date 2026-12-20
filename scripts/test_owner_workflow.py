"""Check routing and secret separation without executing hosted workflows."""
from pathlib import Path
import subprocess
import unittest

import yaml


class WorkflowTests(unittest.TestCase):
    def test_owner_jobs(self):
        root = Path(__file__).resolve().parents[1] / ".github/workflows"
        caller = yaml.safe_load((root / "organization-governance.yml").read_text())
        worker = (root / "governance-owner.yml").read_text()
        jobs = yaml.safe_load(worker)["jobs"]
        for key, owner in (("brainwav", "brAInwav-io"), ("college", "DNColleges-Curriculum")):
            job = caller["jobs"][key]
            self.assertIn(f"vars.{key.upper()}_GOVERNANCE == 'enabled'", job["if"])
            self.assertEqual(job["with"]["owner"], owner)
            self.assertEqual(job["concurrency"], {"group": f"governance-{key}", "queue": "max"})
            self.assertNotIn("secrets", job)
            self.assertEqual(job["uses"], "./.github/workflows/governance-owner.yml")
        self.assertNotIn("secrets.GOVERNANCE_", worker)
        self.assertNotIn("ORG_ADMIN_TOKEN", str(jobs["publish"]))
        self.assertNotIn("ORG_PRIVATE_KEY", str(jobs["rules"]))
        self.assertEqual(jobs["rules"]["needs"], "publish")
        for job, suffix in (("rules", "admin"), ("publish", "publisher"), ("stack-audit", "publisher")):
            self.assertEqual(jobs[job]["environment"], "governance-${{ inputs.owner }}-" + suffix)
            self.assertIn("refs/heads/main", jobs[job]["if"])
            env = jobs[job]["steps"][-1]["env"]
            self.assertEqual(env["GOVERNANCE_OWNER"], "${{ inputs.owner }}")
            self.assertEqual(env["GOVERNANCE_REPOSITORY_IDS"], "${{ secrets.ORG_REPOSITORY_IDS }}")

    def test_scheduled_apply_requires_the_owners_rollout(self):
        path = Path(__file__).resolve().parents[1] / ".github/workflows/organization-governance.yml"
        jobs = yaml.safe_load(path.read_text())["jobs"]
        for owner in ("brainwav", "college"):
            with self.subTest(owner=owner):
                inputs = jobs[owner]["with"]
                rollout = f"vars.{owner.upper()}_ROLLOUT"
                self.assertEqual(inputs["rollout"], "${{ " + rollout + " || 'pilot' }}")
                self.assertEqual(inputs["mode"], "${{ inputs.mode || (" + rollout +
                                 " == 'enabled' && 'apply' || 'publish') }}")

    def test_verify_can_skip_publication_but_apply_requires_success(self):
        jobs = self.owner_jobs()
        self.assertTrue(jobs["publish"]["if"].endswith("(inputs.mode == 'publish' || inputs.mode == 'apply')"))
        condition = " ".join(jobs["rules"]["if"].split())
        self.assertTrue(condition.startswith(
            "!cancelled() && (inputs.mode == 'verify' || needs.publish.result == 'success') && "))
        self.assertTrue(condition.endswith(" && (inputs.mode == 'verify' || inputs.mode == 'apply')"))

    def test_rules_receive_proofs_from_the_owner_publisher(self):
        jobs = self.owner_jobs()
        self.assertEqual(jobs["publish"]["outputs"]["proofs"], "${{ steps.audit.outputs.proofs }}")
        rules = jobs["rules"]["steps"][-1]
        self.assertIn("reconcile_governance.py", rules["run"])
        self.assertEqual(rules["env"]["PROOFS"], "${{ needs.publish.outputs.proofs }}")

    def test_only_required_settings_are_checked(self):
        jobs = self.owner_jobs()
        common = {"APP_ID", "PILOT_ID", "CI_PROFILES", "REPOSITORY_IDS"}
        app = {"CLIENT_ID", "PRIVATE_KEY"}
        for name, extra in [("stack-audit", app), ("publish", app | {"LABEL_SYNC_TOKEN"}),
                            ("rules", {"ADMIN_TOKEN"})]:
            checks = jobs[name]["steps"][0]["env"]
            self.assertEqual(set(checks), {"CHECK_ORG_" + key for key in common | extra})
            for key, expression in checks.items():
                condition = "inputs.owner != 'DNColleges-Curriculum' || " if key.endswith("_IDS") else ""
                self.assertEqual(expression, "${{ " + condition + "secrets." + key[6:] + " != '' }}")

    def test_missing_setting_stops_each_job_before_checkout(self):
        for job in self.owner_jobs().values():
            guard = job["steps"][0]
            flags = dict.fromkeys(guard["env"], "true")
            self.assertEqual(self.check_settings(guard, flags).returncode, 0)
            for key in flags:
                with self.subTest(job=guard["name"], missing=key):
                    result = self.check_settings(guard, flags | {key: "false"})
                    self.assertEqual(result.returncode, 1)
                    self.assertIn(key[6:], result.stdout)

    @staticmethod
    def check_settings(guard, flags):
        return subprocess.run(["bash", "-eu", "-c", guard["run"]], env=flags,
                              text=True, capture_output=True, check=False)

    @staticmethod
    def owner_jobs():
        path = Path(__file__).resolve().parents[1] / ".github/workflows/governance-owner.yml"
        return yaml.safe_load(path.read_text())["jobs"]

    def test_scanner_and_publisher_keep_separate_permissions(self):
        jobs = self.owner_jobs()
        for name, permission in (("stack-audit", "read"), ("publish", "write")):
            job = jobs[name]
            self.assertNotIn("ORG_ADMIN_TOKEN", str(job))
            token, = [step["with"] for step in job["steps"] if step.get("id") == "publisher"]
            self.assertEqual(token["permission-checks"], permission)
            self.assertEqual(token["client-id"], "${{ secrets.ORG_CLIENT_ID }}")
            self.assertEqual(token["owner"], "${{ inputs.owner }}")
        self.assertNotIn("ORG_LABEL_SYNC_TOKEN", str(jobs["stack-audit"]))
        proof = jobs["publish"]["steps"][-1]["env"]["STACK_OSV_PROOFS"]
        self.assertEqual(proof, "${{ needs.stack-audit.result == 'success' && needs.stack-audit.outputs.verified || '{}' }}")
