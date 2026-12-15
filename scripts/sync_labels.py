"""Reconcile the shared manifest across active projects, preserving repository-only labels."""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

OWNER = "jscraik"
MANIFEST = Path(__file__).resolve().parents[1] / ".github/labels.yml"


class InventoryError(ValueError):
    """Safe to display in public logs. Never include repository or account names."""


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
    import yaml

    try:
        rows = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError("Invalid manifest") from exc
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty label manifest")
    wanted = dict(map(label, rows))
    if len({name.casefold() for name in wanted}) != len(rows):
        raise ValueError("Duplicate label names in manifest")
    return wanted


def github(*args):
    result = subprocess.run(
        ["gh", *args], check=True, capture_output=True, text=True, timeout=60
    )
    return result.stdout


def rows(endpoint):
    pages = json.loads(github("api", "--paginate", "--slurp", endpoint))
    if not isinstance(pages, list) or not pages or not all(isinstance(page, list) for page in pages):
        raise ValueError("Incomplete GitHub inventory")
    return [row for page in pages for row in page]


def inventory(repository):
    return {
        row["name"]: (row["color"].lower(), row["description"] or "")
        for row in rows(f"repos/{repository}/labels?per_page=100")
    }


def changes(wanted, current):
    names = {name.casefold() for name in current}
    for name in wanted.keys() - current.keys():
        if name.casefold() in names:
            raise ValueError(f"Local label differs only by case: {name}")
    return [name for name, fields in wanted.items() if current.get(name) != fields]


def eligible(repo):
    if repo["owner"]["login"].lower() != OWNER:
        raise InventoryError("The inventory includes a repository with a different owner")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", repo["name"]) or repo["name"] in (".", ".."):
        raise InventoryError("Invalid repository name in inventory")
    flags = [repo[key] for key in ("fork", "archived", "disabled")]
    if not all(isinstance(flag, bool) for flag in flags):
        raise InventoryError("Missing repository eligibility information")
    return not any(flags)


def discover(minimum):
    if json.loads(github("api", "user"))["login"].lower() != OWNER:
        raise InventoryError("Token account does not match the expected owner")
    repos = rows("user/repos?affiliation=owner&per_page=100&sort=full_name")
    active = [r for r in repos if eligible(r)]
    targets = {r["id"]: f'{OWNER}/{r["name"]}' for r in active}
    private = sum(r["private"] for r in active)
    print(f"Owner verified. Visible {len(repos)}, active {len(active)}, private active {private}", flush=True)
    if len(targets) != len(active) or len(targets) != len(set(targets.values())):
        raise InventoryError("Duplicate repository in paginated inventory")
    if len(targets) < max(1, minimum):
        raise InventoryError(f"Expected at least {max(1, minimum)} active projects. Check token visibility")
    return targets


def update(repository, wanted, current, pending):
    for name in pending:
        color, description = wanted[name]
        action = "edit" if name in current else "create"
        github("label", action, "--repo", repository, f"--color={color}",
               f"--description={description}", "--", name)
        time.sleep(3.2)  # Pace the initial rollout across hundreds of missing labels.


def reconcile(repository, wanted, apply):
    current = inventory(repository)
    local = {k: v for k, v in current.items() if k not in wanted}
    pending = changes(wanted, current)
    if apply:
        update(repository, wanted, current, pending)
        current = inventory(repository)
        pending = changes(wanted, current)
        if changes(local, current):
            raise ValueError("Project labels changed")
    if pending:
        raise ValueError(f"Shared label drift ({len(pending)})")


ERRORS = (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, ImportError)


def run(wanted, apply, minimum):
    targets = discover(minimum)
    failed = 0
    for index, repository in enumerate(sorted(targets.values()), 1):
        display = f"Project {index}" if os.getenv("GITHUB_ACTIONS") else repository
        try:
            reconcile(repository, wanted, apply)
            print(f"{display}: verified {len(wanted)} shared labels", flush=True)
        except ERRORS as exc:
            failed += 1
            reason = str(exc) if type(exc) is ValueError and not os.getenv("GITHUB_ACTIONS") else type(exc).__name__
            print(f"{display}: verification failed ({reason})", file=sys.stderr)
    if discover(minimum) != targets:
        raise InventoryError("Repository inventory changed during sync")
    print(f"Verified {len(targets) - failed}/{len(targets)} active projects")
    return int(bool(failed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Create or update before verification")
    parser.add_argument("--minimum", type=int, default=1, help="Minimum expected active projects")
    args = parser.parse_args()
    try:
        return run(manifest(MANIFEST), args.apply, args.minimum)
    except InventoryError as exc:
        print(exc, file=sys.stderr)
        return 1
    except ERRORS as exc:
        print(f"Check manifest, account access and inventory ({type(exc).__name__})", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
