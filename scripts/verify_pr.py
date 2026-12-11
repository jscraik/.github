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


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sections(text):
    text = text.replace("\r\n", "\n")
    text = re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.S)
    text = re.sub(r"(?ms)^ {0,3}(```+|~~~+)[^\n]*\n.*?(?:^ {0,3}\1[ \t]*$|\Z)", "", text)
    parts = re.split(r"^## (.+)$", text, flags=re.M)
    require(parts[1::2] == SECTIONS, "Restore the five template headings in order")
    return dict(zip(SECTIONS, parts[2::2], strict=True))


def meaningful(value):
    value = value.strip().strip("*_` ")
    return bool(value and not EMPTY.fullmatch(value) and re.search(r"\w", value))


def fields(expected, supplied):
    result = {}
    for section in SECTIONS:
        labels = [name for name, _ in FIELD.findall(expected[section])]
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
    match = RESULT.search(value)
    require(match, "Record pass, fail, blocked or not run for each command")
    if match[0].lower() in ("blocked", "not run"):
        require(meaningful(value[match.end():]), "Explain why validation was blocked or not run")
    else:
        require(re.search(r"`[^`\n]+`", value), "Put the exact command in backticks")


def check(template, body, head, base):
    expected, supplied = sections(template), sections(body)
    labels = [label for _, label in TASK.findall(expected["Readiness"])]
    tasks = TASK.findall(supplied["Readiness"])
    require(labels and [(mark.lower(), label) for mark, label in tasks] ==
            [("x", label) for label in labels], "Complete the exact Readiness checklist in order")
    data = fields(expected, supplied)
    if "Head SHA" in data:
        for field, sha in (("Head SHA", head), ("Base SHA", base)):
            require(data[field][0].strip("`") == sha, f"Refresh {field} for this PR")
        tested = data["Tested SHA and environment"][0]
        require(re.search(r"\b[0-9a-f]{40}\b.+\w", tested), "Give the full tested SHA and environment")
        for command in data["Command"]:
            check_result(command)
    else:
        proof = supplied["Evidence"].split("**Limitations:**")[0].split("**Validation:**")[-1]
        require(head in supplied["Evidence"], "Include the current full head SHA under Validation")
        require(RESULT.search(proof), "Record the validation outcome")
        require(re.search(r"`[^`\n]+`[^\n]*\b(?:pass|fail)(?:ed)?\b", proof, re.I)
                or re.search(r"(?:blocked|not run)\W+\w+", proof, re.I), "Give a command and result or a blocker")


if __name__ == "__main__":
    pr = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())["pull_request"]
    try:
        check(Path(sys.argv[1]).read_text(), pr["body"] or "", pr["head"]["sha"], pr["base"]["sha"])
    except ValueError as error:
        sys.exit(str(error))
    print("PASS description structure and revision references. Review the evidence separately.")
