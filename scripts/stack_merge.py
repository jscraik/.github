"""Final check for the separately approved, PR-only stack merge App."""

import json
import os
import re
import sys
from datetime import datetime, timezone
from urllib.parse import quote

import publish_governance as pub
from stack_evidence import binding, chain, prior_expiry


def require(value):
    if not value:
        raise ValueError("Missing or stale protected merge evidence")


def required_rules(repo, branch, app):
    rules = pub.pages(f"{repo}/rules/branches/{quote(branch, safe='')}")
    require(any(r["type"] == "update" for r in rules))
    checks = {item["context"] for rule in rules if rule["type"] == "required_status_checks"
              and rule["parameters"]["strict_required_status_checks_policy"] is True
              for item in rule["parameters"]["required_status_checks"]
              if item.get("integration_id") == app}
    require({"governance/ci", "governance/osv"} <= checks)


def target(project, pulls, number, branch, base, head):
    pull, = [p for p in pulls if p["number"] == number]
    require(pull["base"]["ref"] == branch and pull["base"]["sha"] == base
            and pull["head"]["sha"] == head and pull["state"] == "open")
    return list(chain(project, pull, pulls))


def merge(project, number, branch, base, head, app, now=None):
    """No deferred merge or auto-merge. Re-read the full chain before submission."""
    require(project["private"] is False and app > 0)
    repo = "repos/" + project["full_name"]
    required_rules(repo, branch, app)
    path = repo + "/pulls?state=open"
    pulls = pub.pages(path, limit=100)
    keys = target(project, pulls, number, branch, base, head)
    by_key = {binding(project, p): p for p in pulls if p["head"]["sha"] != p["base"]["sha"]}
    expiries = []
    for key in keys:
        sha = by_key[key]["head"]["sha"]
        runs = pub.pages(f"{repo}/commits/{sha}/check-runs?filter=latest", "check_runs")
        expiry = prior_expiry(runs, sha, key, app, now)
        require(expiry is not None)
        expiries.append(expiry)
    require(target(project, pub.pages(path, limit=100), number, branch, base, head) == keys)
    live = pub.api(f"{repo}/pulls/{number}")
    require(live["state"] == "open" and not live["draft"] and live["mergeable"] is True
            and live["mergeable_state"] == "clean" and binding(project, live) == keys[0])
    # Reserve more than the API timeout. No retry with an old decision.
    require(min(expiries) > (now or datetime.now(timezone.utc)).timestamp() + 120)
    result = pub.api(f"{repo}/pulls/{number}/merge", {"sha": head, "merge_method": "squash"}, "PUT")
    require(result.get("merged") is True)


def main():
    name = os.environ["REPOSITORY"]
    branch = os.environ["BASE_BRANCH"]
    require(re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", name))
    approved = json.loads(os.environ["STACK_MERGE_TARGETS"])[name]
    require(isinstance(approved["branches"], list) and branch in approved["branches"])
    require(name.split("/")[0] == os.environ["STACK_MERGE_OWNER"])
    if sys.argv[1:] == ["--select"]:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            print("repository=" + name.split("/")[1], file=out)
        return
    project = pub.api("repos/" + name)
    require(project["full_name"] == name and project["id"] == approved["id"])
    merge(project, int(os.environ["PR_NUMBER"]), branch, os.environ["BASE_SHA"],
          os.environ["HEAD_SHA"], int(approved["publisher"]))


if __name__ == "__main__":
    main()
