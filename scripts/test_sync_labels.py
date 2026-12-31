"""Exercise label mutations without contacting GitHub."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

import yaml

import sync_labels as sync


class LabelSyncTests(unittest.TestCase):
    wanted = {"type: test": ("abcdef", "Tests"), "ci": ("123456", "Builds")}

    def setUp(self):
        self.enterContext(patch.object(sync.time, "sleep"))

    def test_one_workflow(self):
        workflow = sync.MANIFEST.parent / "workflows/label-sync.yml"
        self.assertEqual(list(workflow.parent.glob("*label-sync.yml")), [workflow])
        config = yaml.load(workflow.read_text(), Loader=yaml.BaseLoader)
        self.assertIn("schedule", config["on"])
        self.assertIn(".github/labels.yml", config["on"]["push"]["paths"])
        self.assertNotIn("pull_request", config["on"])
        job = config["jobs"]["sync"]
        self.assertIn("refs/heads/main", job["if"])
        step = job["steps"][-1]
        self.assertIn("scripts/sync_labels.py --minimum 23 --apply", step["run"])
        self.assertEqual(step["env"]["GH_TOKEN"], "${{ secrets.LABEL_SYNC_TOKEN }}")

    def test_invalid_manifest_before_writes(self):
        row = {"name": "Bug", "color": "abcdef", "description": "Defect"}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "labels.yml"
            for rows in ([], [row, dict(row, name="bug")], [row, dict(row, color="bad")]):
                path.write_text(json.dumps(rows))
                with self.assertRaises(ValueError):
                    sync.manifest(path)

    def test_inventory_reads_all_pages(self):
        pages = [[{"name": name, "color": color.upper(), "description": desc}]
                 for name, (color, desc) in self.wanted.items()]
        with patch.object(sync, "github", return_value=json.dumps(pages)) as gh:
            self.assertEqual(sync.inventory("example/project"), self.wanted)
            gh.assert_called_once_with("api", "--paginate", "--slurp", "repos/example/project/labels?per_page=100")

    def test_only_create_or_edit_drift_then_read_back(self):
        before = {"ci": ("aaaaaa", ""), "local": ("123456", "Mine")}
        with patch.object(sync, "inventory", side_effect=[before, before | self.wanted]) as read:
            with patch.object(sync, "github") as gh:
                sync.reconcile("example/project", self.wanted, True)
        self.assertEqual(read.call_count, 2)
        self.assertEqual(gh.call_args_list, [
            call("label", "create", "--repo", "example/project", "--color=abcdef", "--description=Tests", "--", "type: test"),
            call("label", "edit", "--repo", "example/project", "--color=123456", "--description=Builds", "--", "ci"),
        ])

    def test_successful_command_without_changes_fails(self):
        with patch.object(sync, "inventory", return_value={}), patch.object(sync, "github"):
            with self.assertRaisesRegex(ValueError, "label drift"):
                sync.reconcile("example/project", self.wanted, True)

    def test_no_writes_on_repeat_or_check(self):
        with patch.object(sync, "inventory", side_effect=[self.wanted, self.wanted, {}]):
            with patch.object(sync, "github") as gh:
                sync.reconcile("example/project", self.wanted, True)
                with self.assertRaisesRegex(ValueError, "label drift"):
                    sync.reconcile("example/project", self.wanted, False)
                gh.assert_not_called()

    def test_case_conflict_stops_before_mutation(self):
        with patch.object(sync, "inventory", return_value={"CI": ("123456", "Local")}):
            with patch.object(sync, "github") as gh:
                with self.assertRaisesRegex(ValueError, "case"):
                    sync.reconcile("example/project", self.wanted, True)
                gh.assert_not_called()

    def test_local_label_loss_fails(self):
        before = self.wanted | {"mine": ("000000", "Local")}
        with patch.object(sync, "inventory", side_effect=[before, self.wanted]):
            with self.assertRaisesRegex(ValueError, "Project labels"):
                sync.reconcile("jscraik/test", self.wanted, True)


class DiscoveryTests(unittest.TestCase):
    repo = dict(id=12, name="private", owner={"login": "jscraik"}, private=True,
                fork=False, archived=False, disabled=False)

    def test_all_pages_and_exclusions(self):
        excluded = [dict(self.repo, **{flag: True}) for flag in ("archived", "fork", "disabled")]
        pages = [excluded, [self.repo, dict(self.repo, name=".github", id=13, private=False)]]
        with patch.object(sync, "github", side_effect=['{"login":"jscraik"}', json.dumps(pages)]) as gh:
            self.assertEqual(sync.discover(2), {12: "jscraik/private", 13: "jscraik/.github"})
            gh.assert_called_with("api", "--paginate", "--slurp",
                                  "user/repos?affiliation=owner&per_page=100&sort=full_name")

    def test_incomplete_or_foreign_inventory_blocks_writes(self):
        foreign = dict(self.repo, owner={"login": "other"})
        for repos in ([], [self.repo], [self.repo, foreign]):
            with patch.object(sync, "github", return_value='{"login":"jscraik"}'):
                with patch.object(sync, "rows", return_value=repos), self.assertRaises(ValueError):
                    sync.run({}, True, 2)

    def test_wrong_identity(self):
        with patch.object(sync, "github", return_value='{"login":"other"}'):
            with self.assertRaisesRegex(sync.InventoryError, "Token account"):
                sync.discover(1)

    def test_insufficient_visibility_reports_only_counts(self):
        rows = [dict(self.repo, name="sensitive-project")]
        with patch.object(sync, "github", return_value='{"login":"jscraik"}'), patch.object(sync, "rows", return_value=rows):
            with patch("sys.stdout", new_callable=io.StringIO) as out, patch("sys.stderr", new_callable=io.StringIO) as err:
                with patch("sys.argv", ["sync_labels.py", "--minimum", "2", "--apply"]):
                    self.assertEqual(sync.main(), 1)
        self.assertIn("active 1, private active 1", out.getvalue())
        self.assertIn("at least 2", err.getvalue())
        self.assertNotIn("sensitive-project", out.getvalue() + err.getvalue())

    def test_repeated_id_blocks_sync(self):
        rows = [self.repo, dict(self.repo, name="another")]
        with patch.object(sync, "github", return_value='{"login":"jscraik"}'), patch.object(sync, "rows", return_value=rows):
            with self.assertRaisesRegex(sync.InventoryError, "Duplicate repository"):
                sync.discover(1)

    def test_drift_fails_but_other_projects_are_checked(self):
        targets = {1: "jscraik/a", 2: "jscraik/b"}
        with patch.object(sync, "discover", return_value=targets):
            with patch.object(sync, "reconcile", side_effect=[ValueError(), None]) as check:
                self.assertEqual(sync.run({}, True, 2), 1)
                self.assertEqual(check.call_count, 2)

    def test_target_change_during_run(self):
        with patch.object(sync, "discover", side_effect=[{1: "jscraik/a"}, {2: "jscraik/b"}]):
            with patch.object(sync, "reconcile"), self.assertRaisesRegex(ValueError, "inventory"):
                sync.run({}, True, 1)
