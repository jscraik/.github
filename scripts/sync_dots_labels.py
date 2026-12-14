"""Reconcile the shared manifest with Dots, preserving repository-only labels."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

REPOSITORY = "jscraik/dots"
MANIFEST = Path(__file__).resolve().parents[1] / ".github/labels.yml"


def label(row):
    if not isinstance(row, dict):
        raise ValueError("Expected a label object")
    name, color, description = (row.get(key) for key in ("name", "color", "description"))
    if not isinstance(name, str) or not name.strip() or name != name.strip() or len(name) > 50:
        raise ValueError("Expected a nonempty label name of at most 50 characters")
    if not isinstance(color, str) or not re.fullmatch("[a-fA-F0-9]{6}", color):
        raise ValueError(f"Invalid color for {name}")
    if not isinstance(description, str) or len(description) > 100:
        raise ValueError(f"Invalid description for {name}")
    return name, (color.lower(), description)


def manifest(path):
    rows = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty label manifest")
    wanted = dict(map(label, rows))
    if len({name.casefold() for name in wanted}) != len(rows):
        raise ValueError("Duplicate label names in manifest")
    return wanted


def github(*args):
    result = subprocess.run(
        ["gh", *args], check=True, stdout=subprocess.PIPE, text=True, timeout=60
    )
    return result.stdout


def inventory():
    pages = json.loads(github("api", "--paginate", "--slurp", f"repos/{REPOSITORY}/labels?per_page=100"))
    if not isinstance(pages, list) or not pages or not all(isinstance(page, list) for page in pages):
        raise ValueError("Incomplete GitHub label inventory")
    return {
        row["name"]: (row["color"].lower(), row["description"] or "")
        for page in pages for row in page
    }


def changes(wanted, current):
    names = {name.casefold() for name in current}
    for name in wanted.keys() - current.keys():
        if name.casefold() in names:
            raise ValueError(f"Local label differs only by case: {name}")
    return [name for name, fields in wanted.items() if current.get(name) != fields]


def reconcile(wanted, apply):
    current = inventory()
    pending = changes(wanted, current)
    if apply:
        for name in pending:
            color, description = wanted[name]
            action = "edit" if name in current else "create"
            github("label", action, "--repo", REPOSITORY, f"--color={color}",
                   f"--description={description}", "--", name)
        pending = changes(wanted, inventory())
    if pending:
        raise ValueError(f"{REPOSITORY} label drift: {', '.join(pending)}")
    print(f"Verified {len(wanted)} shared labels on {REPOSITORY}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Create or update before verification")
    try:
        args = parser.parse_args()
        reconcile(manifest(MANIFEST), args.apply)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
