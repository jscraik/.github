"""Exercise PR label reconciliation without GitHub credentials."""

import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import yaml

import classify_pr as labels
import publish_governance as publisher
from test_governance_rollout import APP, CHECKS, PR, run


def pull(*names):
    return dict(PR, labels=[{"name": name} for name in names])


class GovernanceWorkflow(unittest.TestCase):
    def test_publisher_dependency_step(self):
        path = Path(__file__).resolve().parents[1] / ".github/workflows/governance.yml"
        workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
        steps = workflow["jobs"]["publish"]["steps"]
        installs = [step["run"] for step in steps if "pip install" in step.get("run", "")]
        self.assertEqual(len(installs), 1)
        self.assertIn("--only-binary=:all:", installs[0].split())


class Classification(unittest.TestCase):
    def test_types(self):
        for prefix, target in labels.TYPES.items():
            self.assertEqual(labels.title_type(prefix + "(core)!: new behaviour"), "type: " + target)
        for bad in ("fix:", "feat:   ", "update: issue", "fix(): empty", "prefix fix: issue"):
            self.assertIsNone(labels.title_type(bad))
        self.assertFalse(labels.classified(pull("type: bug", "type: docs")))
        self.assertFalse(labels.classified(pull("type: docs")))

    def test_path_rules(self):
        files = [{"filename": path} for path in (
            "README.md", ".github/actions/build/action.yml", "tests/app.py", "a/package-lock.json")]
        self.assertEqual(labels.areas(files), {"area: docs", "area: ci", "area: tests",
                                              "area: deps", "area: build"})
        self.assertEqual(labels.areas([{"filename": "app.py"}]), set())
        self.assertEqual(labels.areas([{"filename": "Dockerfile.cache/README.md"}]), {"area: docs"})

    @patch("classify_pr.write_labels")
    def test_title_change_preserves_other_labels(self, write):
        prior = ("project", "type: custom", "priority: p1", "area: cli")
        before = pull(*prior, "type: docs")
        after = pull(*prior, "type: bug", "area: docs")
        files = Mock(return_value=[{"filename": "README.md"}])
        self.assertIsNone(labels.reconcile("repo", before, Mock(side_effect=[before, after]), files))
        write.assert_called_once_with("repo/issues/1/labels", {"type: bug", "area: docs"}, {"type: docs"})
        write.reset_mock()
        self.assertIsNone(labels.reconcile("repo", after, Mock(return_value=after), files))
        write.assert_not_called()

    @patch("classify_pr.write_labels")
    def test_incomplete_files_or_invalid_title(self, write):
        self.assertTrue(labels.reconcile("repo", PR, Mock(), Mock(return_value=[])))
        self.assertTrue(labels.reconcile("repo", dict(PR, title="no type"), Mock(), Mock()))
        changed = Mock(return_value=dict(PR, title="docs: retitled"))
        self.assertTrue(labels.reconcile("repo", pull(), changed, Mock(return_value=[{"filename": "x"}])))
        write.assert_not_called()

    @patch("classify_pr.write_labels")
    def test_failed_readback(self, write):
        for saved in (pull(), dict(PR, title="feat: new"), dict(PR, head={"sha": "other"}),
                      dict(PR, draft=True), dict(PR, state="closed")):
            files = Mock(return_value=[{"filename": "app.py"}])
            self.assertTrue(labels.reconcile("repo", pull(), Mock(side_effect=[pull(), saved]), files))

    @patch("classify_pr.subprocess.run")
    @patch.dict("os.environ", {"LABEL_SYNC_TOKEN": "fixture"})
    def test_only_add_and_delete_specific_type(self, run):
        labels.write_labels("repo/issues/1/labels", {"type: bug"}, {"type: ci"})
        first, second = run.call_args_list
        self.assertIn("POST", first.args[0])
        self.assertEqual(first.kwargs["input"], '{"labels": ["type: bug"]}')
        self.assertIn("DELETE", second.args[0])
        self.assertIn("repo/issues/1/labels/type%3A%20ci", second.args[0])

    @patch("publish_governance.publish")
    @patch("publish_governance.review_failure", return_value=None)
    @patch("publish_governance.api", return_value=PR)
    @patch("publish_governance.pages", return_value=[])
    @patch("classify_pr.reconcile", side_effect=OSError)
    def test_label_failure_blocks_proof(self, reconcile, pages, api, review, publish):
        pages.return_value = [run("lint", 1)]
        self.assertFalse(publisher.evaluate("repo", PR, {"lint": 1}, APP, "proof", True))
        checks = {call.args[2]: call.args[3] for call in publish.call_args_list}
        self.assertEqual(checks, {CHECKS[0]: True, CHECKS[1]: True, "governance/labels": False})
        self.assertTrue(publisher.label_failure("repo", PR, False))
        reconcile.assert_called_once()
