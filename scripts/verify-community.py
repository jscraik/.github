"""Check the shared defaults or one project's Skills SDK template extension."""

import argparse
import re
import sys
from graphlib import TopologicalSorter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / ".github/pull_request_template.md"
MASTER = {
    "Summary": "Problem|Change|Intended outcome|Out of scope",
    "Impact and risk": "Public API impact|Schema impact|Provider impact|Runtime impact|Distribution impact|Compatibility impact|Risk and rollback",
    "Evidence": "Before|After|Operator path|Evidence|Untested paths and limitations|Regression coverage|Untested or blocked paths",
    "Reviewer focus": "Reviewer focus",
    "Readiness": "Create readiness|Update readiness|Guarded body refresh|CodeRabbit|Codex|Unresolved findings",
}
EXTRA = {
    "Summary": "Requirement and acceptance criteria",
    "Evidence": "Repository and branch|Base SHA|Head SHA|Tested SHA and environment|Command|Project validators and formal checks|Visual evidence|AI assistance",
    "Readiness": "Hosted checks and CircleCI|Independent review and approvals|Mergeability and remaining blockers",
}


SHARED_TASKS = (
    'The branch is dedicated to this change and is not the default branch.',
    'Core, provider, runtime, and distribution claims are separated.',
    'Public contracts include schema and compatibility proof, or I explained why they are unaffected.',
    'Required validation passed without a waiver or suppression.',
    'Private package source, generated receipts, and credentials are absent.',
    "I followed the project's PR body update rules, including its receipt-bound helper where required.",
    'The branch will be removed after merge in line with project policy.',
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


def check_fields(body, expected):
    fields = re.findall(r"^- ([^:\n]+):\s*$", body, re.M)
    order = expected.split("|")
    require([name for name in fields if name in order] == order, f"Missing, repeated or reordered fields in {expected}")


def outside_examples(text):
    """Only accept fields outside Markdown fences, including unclosed blocks."""
    fence = ""
    for line in text.splitlines():
        if fence:
            close = line.rstrip().lstrip(" ") if not line.startswith("    ") else ""
            if len(close) >= len(fence) and not close.strip(fence[0]):
                fence = ""
            continue
        match = re.match(r"^ {0,3}(```+|~~~+)", line)
        if match:
            fence = match[1]
        else:
            yield line


def template(path, shared):
    raw = path.read_text(encoding="utf-8")
    require(raw.count("<!--") == raw.count("-->"), "Unclosed comment")
    visible = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    visible = "\n".join(outside_examples(visible))
    parts = re.split(r"^## ([^\n]+)$", visible, flags=re.M)
    require(parts[1::2] == list(MASTER), "Expected the five Skills SDK headings in order")
    for heading, body in zip(parts[1::2], parts[2::2], strict=True):
        check_fields(body, MASTER[heading])
        if shared and heading in EXTRA:
            check_fields(body, EXTRA[heading])
    tasks = tuple(re.findall(r"^- \[ \] (.+)$", parts[-1], re.M))
    if shared:
        require(tasks == SHARED_TASKS, "Restore the exact shared checklist in order")
    else:
        require(any(tuple(t for t in tasks if t in contract) == contract
                    for contract in (SDK_TASKS, SHARED_TASKS)), "Missing SDK or shared checklist items")
    require(not re.search(r"^- \[[xX]\]", visible, re.M), "Pre-checked task")


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def form(path, labels):
    data = load(path)
    require(not set(data.get("labels", [])) - labels, f"Unknown label in {path.name}")
    ids = [field["id"] for field in data["body"] if field["type"] != "markdown"]
    require(all(re.fullmatch(r"[A-Za-z0-9_-]+", key) for key in ids), f"Invalid field ID in {path.name}")
    require(ids and len(ids) == len(set(ids)), f"Missing or repeated inputs in {path.name}")
    require(any(field.get("validations", {}).get("required") for field in data["body"]), path.name)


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


def plan():
    text = (ROOT / ".agent/PLANS.md").read_text(encoding="utf-8")
    block, = re.findall(r"```yaml\n(.*?)\n```", text, re.S)
    tasks = yaml.safe_load(block)["tasks"]
    graph = {task["id"]: task["depends_on"] for task in tasks}
    require(graph and len(graph) == len(tasks), "Duplicate or missing task IDs")
    require(set(TopologicalSorter(graph).static_order()) == set(graph), "Unknown task dependency")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, help="Check only a local extension against the SDK master")
    args = parser.parse_args()
    template(args.template or DEFAULT, args.template is None)
    if args.template is None:
        forms()
        plan()
    print("PASS local template structure" if args.template else "PASS shared PR, eight forms, labels, chooser and plan")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as exc:
        sys.exit(f"FAIL {exc}")
