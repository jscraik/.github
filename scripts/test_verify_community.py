"""Exercise the shared template without modifying the working tree."""

import json
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK = runpy.run_path(str(Path(__file__).with_name("verify-community.py")))
SOURCE = CHECK["DEFAULT"].read_text(encoding="utf-8")


SDK_EXAMPLE = """## Summary
- Problem:
- Change:
- Intended outcome:
- Out of scope:
## Impact and risk
- Public API impact:
- Schema impact:
- Provider impact:
- Runtime impact:
- Distribution impact:
- Compatibility impact:
- Risk and rollback:
## Evidence
- Before:
- After:
- Operator path:
- Evidence:
- Untested paths and limitations:
- Regression coverage:
- Untested or blocked paths:
## Reviewer focus
- Reviewer focus:
## Readiness
- Create readiness:
- Update readiness:
- Guarded body refresh:
- CodeRabbit:
- Codex:
- Unresolved findings:
"""


class TemplateTests(unittest.TestCase):
    def test_shared(self):
        CHECK["template"](CHECK["DEFAULT"], True)

    def test_branch_cleanup_is_a_repository_setting_not_a_checkbox(self):
        self.assertNotIn("cleanup", "".join(CHECK["SHARED_TASKS"]).lower())
        self.assertEqual(CHECK["SHARED_TASKS"][-1],
                         "I followed the project's PR body update rules, including its receipt-bound helper where required.")
        self.assertEqual(len(re.findall(r"^- \[ \] ", SOURCE, flags=re.M)), len(CHECK["SHARED_TASKS"]))

    def test_template_marks_advisory_fields(self):
        comment = "Advisory during the rollout: PR structure, Evidence categories and PR artifacts may be omitted."
        self.assertIn(comment, SOURCE)
        for name in ("PR structure", "Evidence categories", "PR artifacts"):
            self.assertIn(f"- {name}:", SOURCE)

    def test_only_local_overrides_can_omit_advisory_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "override.md"
            text = SOURCE
            for label in ("PR structure", "Evidence categories", "PR artifacts"):
                text = text.replace(f"- {label}:\n", "")
                path.write_text(text, encoding="utf-8")
                CHECK["template"](path, False)
                with self.assertRaises(ValueError):
                    CHECK["template"](path, True)
            path.write_text(text.replace("- Command:\n", ""), encoding="utf-8")
            with self.assertRaises(ValueError):
                CHECK["template"](path, False)

    def test_template_path_matches_main(self):
        root = CHECK["ROOT"]
        path = ".github/PULL_REQUEST_TEMPLATE.md"
        names = [p.name for p in (root / ".github").iterdir()
                 if p.name.casefold() == "pull_request_template.md"]
        self.assertEqual(names, ["PULL_REQUEST_TEMPLATE.md"])
        self.assertEqual(CHECK["DEFAULT"], root / path)
        for name in ("AGENTS.md", "README.md", "PR-SHEPHERD.md"):
            self.assertIn(f"]({path})", (root / name).read_text(encoding="utf-8"))

    def test_evidence_uses_only_base_contract(self):
        workflow = CHECK["ROOT"] / ".github/workflows/require-checklist.yml"
        checkout, verify = CHECK["load"](workflow)["jobs"]["evidence"]["steps"]
        self.assertTrue(checkout["uses"].startswith("actions/checkout@"))
        self.assertEqual(checkout["with"]["ref"], "${{ github.event.pull_request.base.sha }}")
        self.assertEqual(checkout["with"]["path"], "base-contract")
        self.assertIs(checkout["with"]["persist-credentials"], False)
        self.assertEqual(verify["run"].split(), [
            "python3", "-I", "base-contract/scripts/verify_pr.py",
            "base-contract/.github/PULL_REQUEST_TEMPLATE.md",
        ])

    EXEMPT = (
        '<!-- {"checkboxId":"run-qa-agent"} --> Set up Verify and test this PR',
        '<!-- {"checkboxId":"2708ad07-9f24-4260-9c11-7dc76a49f2e3"} --> <strong title="x">Autofix</strong> · y',
        '<!-- {"checkboxId": "2708ad07-9f24-4260-9c11-7dc76a49f2e3", "radioGroupId": "utg-output-choice-group-1"} --> Create a new PR',
        '<!-- {"checkboxId":"custom-finishing-touch:harness%20docs%20parity-create-pr"} --> harness docs parity',
        '<!-- {"checkboxId":"e9bb8d72-00e8-4f67-9cb2-caf3b22574fe"} --> Trigger a manual review',
        '<!-- {"checkboxId":"a-control-added-later"} --> Anything new',
        "Run the slow suite (optional)",
    )
    ENFORCED = (
        "Required validation passed without a waiver or suppression.",
        "Set up Verify and test this PR",
        'Merge now <!-- {"checkboxId":"run-qa-agent"} -->',
        '<!-- {"checkboxId":"x"',
        '<!-- {"checkboxId":""} --> Empty id',
        '<!-- {"other":"run-qa-agent"} --> Different key',
        "<!-- comment --> I reviewed the change",
    )

    def checklist_pattern(self):
        workflow = CHECK["ROOT"] / ".github/workflows/require-checklist.yml"
        step = CHECK["load"](workflow)["jobs"]["checklist"]["steps"][0]
        return step["with"]["skipDescriptionRegex"]

    def test_checklist_exempts_only_marked_or_optional_items(self):
        pattern = re.compile(self.checklist_pattern())
        for line in self.EXEMPT:
            with self.subTest(exempt=line):
                self.assertTrue(pattern.search(line))
        for line in self.ENFORCED:
            with self.subTest(enforced=line):
                self.assertFalse(pattern.search(line))

    @unittest.skipUnless(shutil.which("node"), "node is needed to run the action's JavaScript regex")
    def test_checklist_pattern_behaves_the_same_in_javascript(self):
        # The action runs new RegExp(pattern, flags).test(item.text), with no flags by default.
        script = "const [p, lines] = [process.argv[1], JSON.parse(process.argv[2])];" \
                 "console.log(JSON.stringify(lines.map(l => new RegExp(p, '').test(l))));"
        lines = list(self.EXEMPT + self.ENFORCED)
        result = subprocess.run(["node", "-e", script, self.checklist_pattern(), json.dumps(lines)],
                                capture_output=True, text=True, check=True, timeout=30)
        self.assertEqual(json.loads(result.stdout),
                         [True] * len(self.EXEMPT) + [False] * len(self.ENFORCED))

    def test_reject_drift(self):
        cases = [
            ("## Evidence", "## Proof"),
            ("- Problem and who it affects:", "- Problem and who it affects:\n- Problem and who it affects:"),
            ("- Command:", "- Command: pass"),
            ("- Before:", "- Unrelated:\n- Before:"),
            ("- Command:", ""),
            ("- Visual evidence:", "<!-- - Visual evidence: -->"),
            ("- Head SHA:", "```text\n- Head SHA:\n```"),
            ("- Head SHA:", "~~~text\n- Head SHA:\n~~~"),
            ("- Head SHA:", "  ````md\n```\n- Head SHA:\n`````"),
            ("- Head SHA:", "~~~~text\n~~~\n- Head SHA:\n~~~~"),
            ("- [ ] Core", "- [x] Core"),
            ("- [ ] Core", "- Core"),
            ("- [ ] Core", "- [ ] Other"),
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

    def test_extension_with_fenced_html(self):
        example = "<!--\n```html\n## Hidden heading\n-->\n```html\n<!-- literal opener\n````\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "extension.md"
            path.write_text(example + SOURCE, encoding="utf-8")
            CHECK["template"](path, False)

    def test_sdk_extension_keeps_its_own_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sdk.md"
            path.write_text(SDK_EXAMPLE + "".join(f"- [ ] {task}\n" for task in CHECK["SDK_TASKS"]))
            CHECK["template"](path, False)
            with self.assertRaises(ValueError):
                CHECK["template"](path, True)
            path.write_text(path.read_text().replace("- Schema impact:", ""))
            with self.assertRaises(ValueError):
                CHECK["template"](path, False)

    def test_unrelated_tasks(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "wrong.md"
            path.write_text(re.sub(r"^- \[ \] .+", "- [ ] unrelated", SOURCE, flags=re.M))
            for shared in (True, False):
                with self.assertRaises(ValueError):
                    CHECK["template"](path, shared)


VERIFY = runpy.run_path(str(Path(__file__).with_name("verify_pr.py")))["check"]
HEAD = "a" * 40
BASE = "b" * 40


def example():
    text = re.sub(r"<!--.*?-->", "", SOURCE, flags=re.S).replace("- [ ] ", "- [x] ")
    values = {"Head SHA": HEAD, "Base SHA": BASE, "Tested SHA and environment": HEAD + " Linux",
              "Command": "`python3 scripts/verify-community.py` → pass"}
    return re.sub(r"^- ([^:\n]+):$", lambda m: m[0] + " " + values.get(m[1], "Checked the guide"), text, flags=re.M)


class DependencyTests(unittest.TestCase):
    def test_missing_pyyaml_gets_an_install_hint(self):
        script = Path(__file__).with_name("verify-community.py")
        code = ("import runpy, sys; sys.modules['yaml'] = None; "
                f"runpy.run_path({str(script)!r}, run_name='__main__')")
        result = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("PyYAML 6 is required", result.stderr)
        self.assertIn("CONTRIBUTING.md", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


class DescriptionTests(unittest.TestCase):
    def test_complete(self):
        VERIFY(SOURCE, example(), HEAD, BASE)
        VERIFY(SOURCE, example().replace("→ pass", "→ pass\n- Command: blocked because offline"), HEAD, BASE)

    def test_longer_fence_closer(self):
        for marker in ("`", "~"):
            with self.subTest(marker=marker):
                fenced = f"{marker * 3}md\n## Hidden heading\n{marker * 4}  \n"
                VERIFY(SOURCE, fenced + example(), HEAD, BASE)

    def test_explained_revision_gap(self):
        body = example().replace(HEAD + " Linux", BASE + " Linux; gap: head only changes docs")
        VERIFY(SOURCE, body, HEAD, BASE)

    def test_fences_and_comments(self):
        for sample in ("```html\n<!--\n````\n", "~~~text\n-->\n~~~~\n",
                       "<!--\n```\n-->\n"):
            VERIFY(SOURCE, sample + example(), HEAD, BASE)
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "extension.md"
                path.write_text(sample + SOURCE, encoding="utf-8")
                CHECK["template"](path, False)
        with self.assertRaises(ValueError):
            VERIFY(SOURCE, example() + "\n<!--", HEAD, BASE)

    def test_outcome_must_be_outside_command(self):
        command = "`python3 -c 'print(\"pass\")'`"
        body = example().replace("`python3 scripts/verify-community.py` → pass", command)
        with self.assertRaises(ValueError):
            VERIFY(SOURCE, body, HEAD, BASE)
        VERIFY(SOURCE, body.replace(command, command + " → fail"), HEAD, BASE)

    def test_unavailable_reviews_are_accepted_but_not_blank(self):
        for field, value in (("CodeRabbit", "Unavailable: usage limit reached"),
                             ("Codex", "Unavailable: not enabled for this repository")):
            with self.subTest(field=field):
                body = example().replace(f"{field}: Checked the guide", f"{field}: {value}")
                self.assertIn(value, body)
                VERIFY(SOURCE, body, HEAD, BASE)
                with self.assertRaises(ValueError):
                    VERIFY(SOURCE, body.replace(value, "TBD"), HEAD, BASE)

    def test_tested_revision_gap(self):
        body = example().replace(HEAD + " Linux", BASE + " Linux")
        for suffix in ("", " Gap:", " Gap: TBD"):
            with self.assertRaises(ValueError):
                VERIFY(SOURCE, body.replace("Linux", "Linux" + suffix), HEAD, BASE)
        VERIFY(SOURCE, body.replace("Linux", "Linux Gap: Only the README changed"), HEAD, BASE)

    def failure(self, body):
        with self.assertRaises(ValueError) as caught:
            VERIFY(SOURCE, body, HEAD, BASE)
        return str(caught.exception)

    def test_names_unticked_readiness_items(self):
        body = example().replace("- [x] Private package", "- [ ] Private package")
        message = self.failure(body)
        self.assertIn("unticked", message)
        self.assertIn('"Private package source, generated receipts, and credentials are absent."', message)
        self.assertNotIn("Core, provider", message)

    def test_names_changed_missing_and_extra_readiness_items(self):
        changed = self.failure(example().replace("- [x] Core, provider", "- [x] Different, provider"))
        self.assertIn('item 2 should be "Core, provider, runtime, and distribution claims are separated."', changed)
        self.assertIn('found "Different, provider', changed)
        last = [line for line in example().splitlines() if line.startswith("- [x] ")][-1]
        self.assertIn("which is missing", self.failure(example().replace(last + "\n", "").replace(last, "")))
        self.assertIn('remove extra item "Another"', self.failure(example().rstrip() + "\n- [x] Another\n"))

    def test_reports_independent_failures_together(self):
        body = example().replace("Head SHA: " + HEAD, "Head SHA: " + BASE)
        body = body.replace("- [x] Core", "- [ ] Core").replace("→ pass", "→ pending")
        message = self.failure(body)
        for expected in ("unticked", "Refresh Head SHA for this PR", "Record pass, fail, blocked or not run"):
            self.assertIn(expected, message)
        self.assertNotIn("Refresh Base SHA", message)

    def test_reject_incomplete_evidence(self):
        cases = [
            ("Head SHA: " + HEAD, "Head SHA: " + BASE),
            ("Base SHA: " + BASE, "Base SHA: " + HEAD),
            ("AI assistance: Checked the guide", "AI assistance: <!-- hidden -->"),
            ("AI assistance: Checked the guide", "AI assistance: TBD"),
            ("- [x] Core", "- [ ] Core"),
            ("- [x] Core", "- [x] Different"),
            ("→ pass", "→ blocked"),
            ("→ pass", "→ pending"),
            ("` → pass", " --expect=pass`"),
            ("→ pass", "→ blocked: TBD"),
            ("→ pass", "→ not run"),
            (HEAD + " Linux", BASE + " Linux"),
            (HEAD + " Linux", BASE + " Linux; gap: TBD"),
            ("Tested SHA and environment: " + HEAD, "Tested SHA and environment:"),
            ("- Command:", "- Missing:"),
        ]
        for old, new in cases:
            with self.subTest(old=old):
                self.assertIn(old, example())
                with self.assertRaises(ValueError):
                    VERIFY(SOURCE, example().replace(old, new, 1), HEAD, BASE)


class FormTests(unittest.TestCase):
    def test_all_forms(self):
        CHECK["forms"]()

    def test_required_answers_and_declarations(self):
        folder = CHECK["ROOT"] / ".github"
        for name in CHECK["REQUIRED"]:
            path, = folder.glob(f"*_TEMPLATE/{name}.yml")
            fields = CHECK["load"](path)["body"]
            inputs = {item["id"]: item for item in fields if "id" in item}
            for key, field in inputs.items():
                self.check_rules(name, inputs, key, field)

    def check_rules(self, name, inputs, key, field):
        options = field["attributes"].get("options", [])
        for rule in [field.get("validations", {}), *options]:
            if isinstance(rule, dict) and rule.get("required") is True:
                with self.subTest(form=name, field=key), self.assertRaises(ValueError):
                    rule["required"] = False
                    CHECK["check_required"](name, inputs)
                rule["required"] = True

    def test_missing_security_confirmation(self):
        path = CHECK["ROOT"] / ".github/ISSUE_TEMPLATE/02-feature-request.yml"
        inputs = {row["id"]: row for row in CHECK["load"](path)["body"] if "id" in row}
        options = inputs["preflight"]["attributes"]["options"]
        options[1]["label"] = "I can help with testing."
        with self.assertRaises(ValueError):
            CHECK["check_required"]("02-feature-request", inputs)
