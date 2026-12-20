"""Check the shared defaults or a shared or Skills SDK template extension."""

import argparse
import re
import sys
from pathlib import Path

try:
    import yaml
except ModuleNotFoundError:
    sys.exit("PyYAML 6 is required: python3 -m pip install 'PyYAML>=6,<7' (see CONTRIBUTING.md)")

from verify_pr import ADVISORY, FIELD, sections, visible_markdown

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / ".github/PULL_REQUEST_TEMPLATE.md"
MASTER = {
    "Summary": "Problem|Change|Intended outcome|Out of scope",
    "Impact and risk": "Public API impact|Schema impact|Provider impact|Runtime impact|Distribution impact|Compatibility impact|Risk and rollback",
    "Evidence": "Before|After|Operator path|Evidence|Untested paths and limitations|Regression coverage|Untested or blocked paths",
    "Reviewer focus": "Reviewer focus",
    "Readiness": "Create readiness|Update readiness|Guarded body refresh|CodeRabbit|Codex|Unresolved findings",
}
SHARED = {
    "Summary": "Problem and who it affects|Change and intended outcome|Issue or requirement and acceptance criteria|Out of scope",
    "Impact and risk": "Public API and schema|Provider|Runtime|Distribution|Compatibility|Risk and rollback",
    "Evidence": (
        "Repository and branch|Base SHA|Head SHA|Tested SHA and environment|"
        "PR structure|Evidence categories|PR artifacts|Steps to reproduce|"
        "Before|After|Command|Regression tests and what they cover|Untested or blocked paths and why|"
        "Visual evidence|AI assistance"
    ),
    "Reviewer focus": "Where to look and how to check",
    "Readiness": (
        "Creation and update checks|PR description update method and result|Hosted checks and CircleCI|"
        "CodeRabbit|Codex|Independent review and approvals|Open threads, owners and next steps|Mergeability and remaining blockers"
    ),
}
NO_DUPLICATE = "I searched issues and discussions and found no duplicate."
PRIVATE = "This is not a security vulnerability disclosure."
CONDUCT = "I agree to follow this project's Code of Conduct."
REQUIRED = {
    "01-bug-report": ("summary repro expected actual version", "preflight", (NO_DUPLICATE, PRIVATE, CONDUCT)),
    "02-feature-request": ("problem proposal", "preflight", (NO_DUPLICATE, PRIVATE)),
    "03-documentation": ("what", "preflight", (NO_DUPLICATE,)),
    "04-task": ("description", None, ()),
    "announcements": ("summary details", None, ()),
    "ideas": ("problem proposal", "checks", ("I searched for existing similar ideas.",)),
    "q-a": ("question", "checks", (
        "I searched existing discussions/issues for duplicates.",
        "I did not include secrets (tokens, keys, passwords).",
    )),
    "show-and-tell": ("what", "checks", ("I have permission to share this content publicly.",)),
}


SHARED_TASKS = (
    'The branch is dedicated to this change and is not the default branch.',
    'Core, provider, runtime, and distribution claims are separated.',
    'Public contracts include schema and compatibility proof, or I explained why they are unaffected.',
    'Required validation passed without a waiver or suppression.',
    'Private package source, generated receipts, and credentials are absent.',
    "I followed the project's PR body update rules, including its receipt-bound helper where required.",
    "I have verified the project's post-merge branch cleanup policy.",
)
SDK_TASKS = (
    'The branch is dedicated to this change and is not `main`.',
    'Core, provider, runtime, and distribution claims are separated.',
    'Public contracts include schema and compatibility proof.',
    'Required validation passed without a waiver or suppression.',
    'Private package source, generated receipts, and credentials are absent.',
    'The PR body was refreshed only through the receipt-bound body helper.',
    'The branch will be removed after merge.',
)


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def check_fields(bodies, contract, exact):
    for heading, expected in contract.items():
        rows = FIELD.findall(bodies[heading])
        order = expected.split("|")
        if not exact and heading == "Evidence":
            present = {key for key, _ in rows}
            order = [key for key in order if key not in ADVISORY or key in present]
        names = [key for key, _ in rows if exact or key in order]
        require(names == order, f"Restore the fields in {heading} in order")
        empty = re.findall(r"^- ([^:\n]+):[ \t]*$", bodies[heading], re.M)
        require([key for key in empty if key in order] == order, f"Leave fields blank in {heading}")


def template(path, shared):
    source = path.read_text(encoding="utf-8")
    bodies = sections(source)
    tasks = tuple(re.findall(r"^- \[ \] (.+)$", bodies["Readiness"], re.M))
    require(not re.search(r"^- \[[xX]\]", visible_markdown(source), re.M), "Pre-checked task")
    if shared:
        check_fields(bodies, SHARED, True)
        require(tasks == SHARED_TASKS, "Restore the exact shared checklist in order")
        return
    contract = SHARED if "- Problem and who it affects:" in bodies["Summary"] else MASTER
    check_fields(bodies, contract, False)
    choices = (SHARED_TASKS,) if contract is SHARED else (SDK_TASKS, SHARED_TASKS)
    require(any(tuple(t for t in tasks if t in rule) == rule for rule in choices),
            "Missing SDK or shared checklist items")


def check_required(name, inputs):
    required, group, declarations = REQUIRED[name]
    for key in required.split():
        field = inputs.get(key, {})
        require(field.get("validations", {}).get("required") is True, f"{name} requires {key}")
    if group:
        checks = inputs.get(group, {})
        options = checks.get("attributes", {}).get("options", [])
        require(checks.get("type") == "checkboxes" and isinstance(options, list), f"Restore {name} checks")
        labels = tuple(item.get("label") for item in options if isinstance(item, dict) and item.get("required") is True)
        require(labels == declarations, f"Restore required declarations in {name}")


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def form(path, labels):
    data = load(path)
    require(not set(data.get("labels", [])) - labels, f"Unknown label in {path.name}")
    ids = [field["id"] for field in data["body"] if field["type"] != "markdown"]
    require(all(re.fullmatch(r"[A-Za-z0-9_-]+", key) for key in ids), f"Invalid field ID in {path.name}")
    require(ids and len(ids) == len(set(ids)), f"Missing or repeated inputs in {path.name}")
    check_required(path.stem, {row["id"]: row for row in data["body"] if row["type"] != "markdown"})


def forms():
    folder = ROOT / ".github"
    labels = {row["name"] for row in load(folder / "labels.yml")}
    issues = folder / "ISSUE_TEMPLATE"
    config = load(issues / "config.yml")
    require(config["blank_issues_enabled"] is False, "Issue chooser changed")
    require(all(link["url"].startswith("https://") for link in config["contact_links"]), "Check contact links")
    for name in ("01-bug-report", "02-feature-request", "03-documentation", "04-task"):
        form(issues / (name + ".yml"), labels)
    for name in ("ideas", "announcements", "q-a", "show-and-tell"):
        form(folder / "DISCUSSION_TEMPLATE" / (name + ".yml"), labels)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, help="Check a local shared or Skills SDK extension")
    args = parser.parse_args()
    template(args.template or DEFAULT, args.template is None)
    if args.template is None:
        forms()
    print("PASS local template structure" if args.template else "PASS shared PR, eight forms, labels and chooser")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as exc:
        sys.exit(f"FAIL {exc}")
