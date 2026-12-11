"""Exercise the shared template without modifying the working tree."""

import runpy
import tempfile
import unittest
from pathlib import Path

CHECK = runpy.run_path(str(Path(__file__).with_name("verify-community.py")))
SOURCE = CHECK["DEFAULT"].read_text(encoding="utf-8")


class TemplateTests(unittest.TestCase):
    def test_shared(self):
        CHECK["template"](CHECK["DEFAULT"], True)

    def test_reject_drift(self):
        cases = [
            ("## Evidence", "## Proof"),
            ("- Problem:", "- Problem:\n- Problem:"),
            ("- Command:", ""),
            ("- Visual evidence:", "<!-- - Visual evidence: -->"),
            ("- Head SHA:", "```text\n- Head SHA:\n```"),
            ("- [ ] Core", "- [x] Core"),
            ("- [ ] Core", "- Core"),
            ("- Before:\n- After:", "- After:\n- Before:"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "template.md"
            for old, new in cases:
                with self.subTest(old=old):
                    self.assertIn(old, SOURCE)
                    path.write_text(SOURCE.replace(old, new, 1), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        CHECK["template"](path, True)
