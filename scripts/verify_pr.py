"""Check the PR description for the base template. No network or write access."""

import json
import os
import re
import sys
from pathlib import Path

SECTIONS = ["Summary", "Impact and risk", "Evidence", "Reviewer focus", "Readiness"]
TASK = re.compile(r"^- \[([ xX])\] (.+)$", re.M)
FIELD = re.compile(r"^- (?:\*\*)?([^:\n]+):(?:\*\*)?[ \t]*(.*)$", re.M)
EMPTY = re.compile(r"(?:tbd|todo|none|pending|n[./]?a\.?|not applicable|unknown|[-.…]+|<.*?>)", re.I)
RESULT = re.compile(r"\b(pass(?:ed)?|fail(?:ed)?|blocked|not run)\b", re.I)
INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
TESTED_SHA = re.compile(r"\b([0-9a-f]{40})\b")
GAP = re.compile(r"(?:[;,.]?[ \t]+\b(?:gap|reason|difference|explanation):[ \t]*"
                 r"|[ \t]+\bbecause[ \t]+)", re.I)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def visible_markdown(text):
    """Ignore fenced examples and comments without parsing one inside the other."""
    lines = []
    fence = ""
    comment = False
    for line in text.splitlines():
        if fence:
            if re.fullmatch(r" {0,3}" + fence + fence[0] + r"*[ \t]*", line):
                fence = ""
            continue
        opening = re.match(r"^ {0,3}(```+|~~~+)", line)
        if opening and not comment:
            fence = opening[1]
            continue
        visible = ""
        while line:
            if comment:
                content, end, line = line.partition("-->")
                require("<!--" not in content, "Unclosed or unmatched comment")
                comment = not end
            else:
                prefix, start, line = line.partition("<!--")
                require("-->" not in prefix, "Unclosed or unmatched comment")
                visible += prefix
                comment = bool(start)
        lines.append(visible)
    require(not comment, "Unclosed comment")
    return "\n".join(lines)


def sections(text):
    text = visible_markdown(text)
    parts = re.split(r"^## (.+)$", text, flags=re.M)
    require(parts[1::2] == SECTIONS, "Restore the five template headings in order")
    return dict(zip(SECTIONS, parts[2::2], strict=True))


def meaningful(value):
    value = value.strip().strip("*_` ")
    return bool(value and not EMPTY.fullmatch(value) and re.search(r"\w", value))


ADVISORY = {"PR structure", "Evidence categories", "PR artifacts"}


def fields(expected, supplied):
    result = {}
    for section in SECTIONS:
        labels = [name for name, _ in FIELD.findall(expected[section])
                  if section != "Evidence" or name not in ADVISORY]
        rows = [(k, v) for k, v in FIELD.findall(supplied[section]) if k in labels]
        order = [name for i, (name, _) in enumerate(rows)
                 if not (name == "Command" and i and rows[i - 1][0] == name)]
        require(order == labels, f"Restore the fields in {section} in order")
        if not labels:
            require(meaningful(supplied[section]), f"Complete {section}")
        for key, value in rows:
            if key == "Validation" and not value:
                continue
            require(meaningful(value), f"Complete {key} on the same line or explain why it does not apply")
            result.setdefault(key, []).append(value.strip())
    return result


def check_result(value):
    commands = list(INLINE_CODE.finditer(value))
    prose = INLINE_CODE.sub(lambda code: " " * len(code[0]), value)
    match = RESULT.search(prose)
    require(match, "Record pass, fail, blocked or not run for each command")
    if match[0].lower() in ("blocked", "not run"):
        require(meaningful(prose[match.end():].lstrip(" :;–—-")), "Explain why validation was blocked or not run")
    else:
        require(commands, "Put the exact command in backticks")


def tested_revision(value, head):
    revision = TESTED_SHA.search(value)
    require(revision, "Give the full tested SHA")
    detail = value[revision.end():].lstrip("` ")
    parts = GAP.split(detail, maxsplit=1)
    require(meaningful(parts[0]), "Include the test environment after the tested SHA")
    if revision[0] != head:
        require(len(parts) == 2 and meaningful(parts[1]), "Explain the tested revision difference with Gap:")


def readiness(expected, supplied):
    """Name the Readiness items to fix, not just that the list is wrong."""
    labels = [label for _, label in TASK.findall(expected["Readiness"])]
    tasks = [(mark.lower(), label) for mark, label in TASK.findall(supplied["Readiness"])]
    prefix = "Complete the exact Readiness checklist in order"
    require(labels, prefix)
    for index, label in enumerate(labels):
        found = tasks[index][1] if index < len(tasks) else None
        if found != label:
            raise ValueError(f'{prefix}: item {index + 1} should be "{label}"'
                             + (f', found "{found}"' if found else ", which is missing"))
    if len(tasks) > len(labels):
        raise ValueError(f'{prefix}: remove extra item "{tasks[len(labels)][1]}"')
    open_items = [label for mark, label in tasks if mark != "x"]
    require(not open_items, f"{prefix}: unticked " + "; ".join(f'"{label}"' for label in open_items))


def evidence(expected, supplied, head, base):
    data = fields(expected, supplied)
    if "Head SHA" in data:
        problems = []
        for field, sha in (("Head SHA", head), ("Base SHA", base)):
            if data[field][0].strip("`") != sha:
                problems.append(f"Refresh {field} for this PR")
        checks = [(tested_revision, data["Tested SHA and environment"][0], head)]
        checks += [(check_result, command) for command in data["Command"]]
        for function, *arguments in checks:
            try:
                function(*arguments)
            except ValueError as error:
                problems.append(str(error))
        require(not problems, "\n".join(problems))
    else:
        proof = supplied["Evidence"].split("**Limitations:**")[0].split("**Validation:**")[-1]
        require(head in supplied["Evidence"], "Include the current full head SHA under Validation")
        require(RESULT.search(proof), "Record the validation outcome")
        require(re.search(r"`[^`\n]+`[^\n]*\b(?:pass|fail)(?:ed)?\b", proof, re.I)
                or re.search(r"(?:blocked|not run)\W+\w+", proof, re.I), "Give a command and result or a blocker")


def check(template, body, head, base):
    """Run every independent check and report all failures together."""
    expected, supplied = sections(template), sections(body)
    problems = []
    for step, arguments in ((readiness, (expected, supplied)), (evidence, (expected, supplied, head, base))):
        try:
            step(*arguments)
        except ValueError as error:
            problems.append(str(error))
    require(not problems, "\n".join(problems))


if __name__ == "__main__":
    pr = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())["pull_request"]
    try:
        check(Path(sys.argv[1]).read_text(), pr["body"] or "", pr["head"]["sha"], pr["base"]["sha"])
    except ValueError as error:
        sys.exit(str(error))
    print("PASS description structure and revision references. Review the evidence separately.")
