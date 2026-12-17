"""Check routing and secret separation without executing hosted workflows."""
from pathlib import Path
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
            self.assertNotIn("secrets", job)
            self.assertEqual(job["uses"], "./.github/workflows/governance-owner.yml")
        self.assertNotIn("secrets.GOVERNANCE_", worker)
        self.assertNotIn("ORG_ADMIN_TOKEN", str(jobs["publish"]))
        self.assertNotIn("ORG_PRIVATE_KEY", str(jobs["rules"]))
        self.assertEqual(jobs["rules"]["needs"], "publish")
        for job, suffix in (("rules", "admin"), ("publish", "publisher")):
            self.assertEqual(jobs[job]["environment"], "governance-${{ inputs.owner }}-" + suffix)
            self.assertIn("refs/heads/main", jobs[job]["if"])
            env = jobs[job]["steps"][-1]["env"]
            self.assertEqual(env["GOVERNANCE_OWNER"], "${{ inputs.owner }}")
            self.assertEqual(env["GOVERNANCE_REPOSITORY_IDS"], "${{ secrets.ORG_REPOSITORY_IDS }}")
