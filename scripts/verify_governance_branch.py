"""Inspect effective GitHub branch rules without a publishing or admin token."""

import argparse
import json
import re
import subprocess
import sys
from urllib.parse import quote


def get(endpoint):
    output = subprocess.check_output(
        ["gh", "api", "--hostname", "github.com", "--method", "GET", endpoint],
        timeout=30,
    )
    return json.loads(output)


def get_pages(endpoint, read=get):
    """Read every page; a silently truncated rule list would hide required checks."""
    rows = []
    for number in range(1, 101):
        page = read(f"{endpoint}?per_page=100&page={number}")
        if not isinstance(page, list):
            raise ValueError("GitHub returned an unexpected rules response")
        rows.extend(page)
        if len(page) < 100:
            return rows
    raise ValueError("Too many branch rules to read")


def summarise(snapshot, rules):
    checks = []
    for rule in rules:
        if rule["type"] != "required_status_checks":
            continue
        for check in rule["parameters"]["required_status_checks"]:
            checks.append({"context": check["context"], "app_id": check.get("integration_id"),
                           "ruleset_id": rule["ruleset_id"]})
    return {"head": snapshot["commit"]["sha"], "protected": snapshot["protected"],
            "effective_rules": sorted({rule["type"] for rule in rules}),
            "ruleset_required_checks": checks}


def inspect(repository, branch, read=get):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository, re.ASCII):
        raise ValueError("Expected owner/repository")
    if any(part in {".", ".."} for part in repository.split("/")):
        raise ValueError("Invalid repository")
    if not branch or branch.startswith("refs/"):
        raise ValueError("Use the exact branch name, without refs/heads/")
    root = f"repos/{repository}"
    ref = quote(branch, safe="")
    endpoint = f"{root}/branches/{ref}"
    before = read(endpoint)
    if before["name"] != branch:
        raise ValueError("GitHub returned a different branch")
    rules = get_pages(f"{root}/rules/branches/{ref}", read)
    result = summarise(before, rules)
    after = read(endpoint)
    if after["name"] != branch or after["commit"]["sha"] != result["head"]:
        raise ValueError("Branch moved during observation")
    if after["protected"] != result["protected"]:
        raise ValueError("Protection changed during observation")
    # Classic branch protection is not read, so an empty check list is not proof of none.
    return {"repository": repository, "branch": branch, "classic_protection": "not_inspected", **result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository")
    parser.add_argument("branch")
    args = parser.parse_args()
    try:
        print(json.dumps(inspect(args.repository, args.branch), sort_keys=True))
    except subprocess.TimeoutExpired:
        parser.exit(2, "Branch governance unverified: gh timed out.\n")
    except subprocess.CalledProcessError as error:
        parser.exit(2, f"Branch governance unverified: gh exited {error.returncode}; "
                       "check the gh output above and your authentication.\n")
    except FileNotFoundError:
        parser.exit(2, "Branch governance unverified: GitHub CLI (gh) not found.\n")
    except ValueError as error:  # includes invalid input and "moved during observation"
        parser.exit(2, f"Branch governance unverified: {error}.\n")
    except (KeyError, OSError, TypeError):
        parser.exit(2, "Branch governance unverified: unexpected GitHub response.\n")


if __name__ == "__main__":
    main()
