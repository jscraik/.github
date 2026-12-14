"""Exercise label mutations without contacting GitHub."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

import yaml

import sync_dots_labels as sync


class LabelSyncTests(unittest.TestCase):
    wanted = {"type: test": ("abcdef", "Tests"), "ci": ("123456", "Builds")}

    def test_separate_dots_job(self):
        workflow = sync.MANIFEST.parent / "workflows/label-sync.yml"
        jobs = yaml.safe_load(workflow.read_text())["jobs"]
        original = jobs["sync"]["steps"][-1]["with"]
        self.assertNotIn(sync.REPOSITORY, original["repository"].splitlines())
        self.assertIs(original["prune"], False)
        self.assertNotIn("scripts/sync_dots_labels.py", workflow.read_text())
        dedicated = workflow.with_name("dots-label-sync.yml")
        self.assertIn(".github/labels.yml", dedicated.read_text())
        step = yaml.safe_load(dedicated.read_text())["jobs"]["dots"]["steps"][-1]
        self.assertIn("scripts/sync_dots_labels.py --apply", step["run"])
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
            self.assertEqual(sync.inventory(), self.wanted)
            gh.assert_called_once_with("api", "--paginate", "--slurp", "repos/jscraik/dots/labels?per_page=100")

    def test_only_create_or_edit_drift_then_read_back(self):
        before = {"ci": ("aaaaaa", ""), "local": ("123456", "Mine")}
        with patch.object(sync, "inventory", side_effect=[before, self.wanted]) as read:
            with patch.object(sync, "github") as gh:
                sync.reconcile(self.wanted, True)
        self.assertEqual(read.call_count, 2)
        self.assertEqual(gh.call_args_list, [
            call("label", "create", "--repo", "jscraik/dots", "--color=abcdef", "--description=Tests", "--", "type: test"),
            call("label", "edit", "--repo", "jscraik/dots", "--color=123456", "--description=Builds", "--", "ci"),
        ])

    def test_successful_command_without_changes_fails(self):
        with patch.object(sync, "inventory", return_value={}), patch.object(sync, "github"):
            with self.assertRaisesRegex(ValueError, "label drift"):
                sync.reconcile(self.wanted, True)

    def test_no_writes_on_repeat_or_check(self):
        with patch.object(sync, "inventory", side_effect=[self.wanted, self.wanted, {}]):
            with patch.object(sync, "github") as gh:
                sync.reconcile(self.wanted, True)
                with self.assertRaisesRegex(ValueError, "label drift"):
                    sync.reconcile(self.wanted, False)
                gh.assert_not_called()

    def test_case_conflict_stops_before_mutation(self):
        with patch.object(sync, "inventory", return_value={"CI": ("123456", "Local")}):
            with patch.object(sync, "github") as gh:
                with self.assertRaisesRegex(ValueError, "case"):
                    sync.reconcile(self.wanted, True)
                gh.assert_not_called()
