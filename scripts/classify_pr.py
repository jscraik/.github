"""Maintain shared PR types and add path areas without replacing other labels."""

import json
import os
import re
import subprocess
from fnmatch import fnmatchcase
from functools import cache
from urllib.parse import quote

from sync_labels import MANIFEST, manifest

TYPES = {"feat": "feature", "fix": "bug", "revert": "chore", "docs": "docs",
         "chore": "chore", "refactor": "refactor", "perf": "perf", "test": "test",
         "build": "build", "ci": "ci", "security": "security", "enhancement": "enhancement"}
MANAGED = {"type: " + value for value in TYPES.values()}


def title_type(title):
    match = re.fullmatch(r"([a-z]+)(?:\([^()\n]+\))?!?: +\S.*", title)
    kind = TYPES.get(match[1]) if match else None
    return "type: " + kind if kind else None


def names(pull):
    return {item["name"] for item in pull["labels"]}


def classified(pull):
    expected = title_type(pull["title"])
    return bool(expected and names(pull) & MANAGED == {expected})


@cache
def rules():
    import yaml

    data = yaml.safe_load(MANIFEST.with_name("labeler.yml").read_text(encoding="utf-8"))
    result = {}
    for area, entries in data.items():
        if not area.startswith("area: "):
            raise ValueError("Unexpected label rule")
        result[area] = [glob for entry in entries for group in entry["changed-files"]
                        for glob in group["any-glob-to-any-file"]]
    if not (MANAGED | set(result)) <= manifest(MANIFEST).keys():
        raise ValueError("Unknown shared label")
    return result


def matches(path, pattern):
    # The shared rules use directory subtrees and recursive basename globs.
    if pattern.endswith("/**"):
        prefix = pattern[:-2]
        if prefix.startswith("**/"):
            return "/" + prefix[3:] in "/" + path
        return path.startswith(prefix)
    if pattern.startswith("**/") and "/" not in pattern[3:]:
        return fnmatchcase(path.rsplit("/", 1)[-1], pattern[3:])
    raise ValueError("Unsupported area pattern")


def areas(files):
    paths = [item["filename"] for item in files]
    return {area for area, patterns in rules().items()
            if any(matches(path, pattern) for pattern in patterns for path in paths)}


def write_labels(endpoint, add, remove):
    env = dict(os.environ, GH_TOKEN=os.environ["LABEL_SYNC_TOKEN"])
    args = ["gh", "api", "--hostname", "github.com", "--silent"]
    if add:
        subprocess.run([*args, endpoint, "--method", "POST", "--input", "-"],
                       input=json.dumps({"labels": sorted(add)}), text=True,
                       env=env, capture_output=True, check=True, timeout=45)
    for label in sorted(remove):
        subprocess.run([*args, endpoint + "/" + quote(label, safe=""), "--method", "DELETE"],
                       env=env, capture_output=True, check=True, timeout=45)


def same_pull(before, after):
    return (after["state"] == "open" and not after["draft"] and before["title"] == after["title"]
            and before["head"]["sha"] == after["head"]["sha"]
            and before["base"]["ref"] == after["base"]["ref"]
            and before["base"]["sha"] == after["base"]["sha"])


def apply_and_verify(repo, pull, api, wanted):
    number = pull["number"]
    current = names(pull)
    if wanted - current or (current & MANAGED) - wanted:
        fresh = api(f"{repo}/pulls/{number}")
        if not same_pull(pull, fresh) or names(fresh) != current:
            return "PR changed before labelling. Retry publication."
        write_labels(f"{repo}/issues/{number}/labels", wanted - current, (current & MANAGED) - wanted)
    saved = api(f"{repo}/pulls/{number}")
    if not same_pull(pull, saved) or not classified(saved) or not wanted <= names(saved):
        return "PR changed or shared labels could not be verified."


def reconcile(repo, pull, api, pages):
    expected = title_type(pull["title"])
    if not expected:
        return "Use a conventional PR title such as fix(scope): describe the change."
    number = pull["number"]
    files = pages(f"{repo}/pulls/{number}/files")
    if len(files) != pull["changed_files"] or len({f["filename"] for f in files}) != len(files):
        return "GitHub returned an incomplete changed-file list."
    return apply_and_verify(repo, pull, api, {expected} | areas(files))
