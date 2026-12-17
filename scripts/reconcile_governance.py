"""Install an additive ruleset only after publisher proof on a real PR."""

import json
import os
import sys
from urllib.parse import quote

from classify_pr import classified
from governance import baseline
from publish_governance import ERRORS, api, bindings_for, contract, identity_for, pages
from sync_labels import OWNER, eligible, repositories, require_coverage, target_owner


def ensure(condition):
    if not condition:
        raise ValueError("Rollout precondition failed")


def rules_match(current, desired):
    for expected in desired["rules"]:
        matches = [r for r in current["rules"] if r["type"] == expected["type"]]
        if len(matches) != 1:
            return False
        actual = matches[0].get("parameters", {})
        for key, value in expected.get("parameters", {}).items():
            if key == "required_status_checks":
                if not matching_checks(actual.get(key, []), value):
                    return False
            elif actual.get(key) != value:
                return False
    return True


def matching_checks(actual, expected):
    return {(r["context"], r["integration_id"]) for r in actual} == {
        (r["context"], r["integration_id"]) for r in expected}


def verify(repo, project, identifier, desired):
    saved = api(f"{repo}/rulesets/{identifier}")
    ensure(saved["id"] == identifier)
    for field in ("name", "target", "enforcement", "conditions", "bypass_actors"):
        ensure(saved[field] == desired[field])
    ensure(rules_match(saved, desired))
    branch = quote(project["default_branch"], safe="")
    effective = pages(f"{repo}/rules/branches/{branch}")
    owned = [r for r in effective if r.get("ruleset_id") == identifier]
    ensure(rules_match({"rules": owned}, desired))
    current = api(repo)
    ensure(current["id"] == project["id"] and current["default_branch"] == project["default_branch"])


def proof(repo, project, app, bindings):
    pulls = pages(f"{repo}/pulls?state=open")
    candidates = [p for p in pulls if p["base"]["ref"] == project["default_branch"] and not p["draft"]]
    proofs = json.loads(os.environ["PROOFS"])
    ensure(isinstance(proofs, list))
    verified = [p for p in candidates if identity_for(project, p, app, bindings) in proofs]
    ensure(bool(verified))
    pr = verified[0]
    head = pr["head"]["sha"]
    ensure(pr["head"]["repo"]["id"] == project["id"])
    current = api(f"{repo}/pulls/{pr['number']}")
    ensure(current["title"] == pr["title"] and classified(current))
    ensure(current["head"]["repo"]["id"] == project["id"])
    ensure(current["base"]["ref"] == project["default_branch"])
    ensure(current["state"] == "open" and current["head"]["sha"] == head)
    ensure(current["base"]["sha"] == pr["base"]["sha"] and not current["draft"])


def reconcile(project, app, bindings, apply):
    repo = f"repos/{target_owner()}/{project['name']}"
    desired = baseline(app)
    existing = pages(f"{repo}/rulesets?includes_parents=true")
    managed = [r for r in existing if r["name"] == desired["name"]]
    ensure(len(managed) <= 1)
    if not managed:
        ensure(apply)
        live = api(repo)
        ensure(live["id"] == project["id"] and live["allow_squash_merge"])
        proof(repo, project, app, bindings)
        current = api(repo)
        ensure(current["id"] == project["id"] and current["default_branch"] == project["default_branch"])
        if target_owner() != OWNER:
            ensure(eligible(current) and current["name"] == project["name"])
        managed = [api(f"{repo}/rulesets", desired)]
    verify(repo, project, managed[0]["id"], desired)


def targets(pilot, rollout):
    ensure(api("user")["login"].lower() == OWNER)
    if not rollout:
        project = api(f"repositories/{pilot}")
        ensure(eligible(project) and project["private"] is True and str(project["id"]) == pilot)
        return {pilot: project}
    repos = repositories(api, pages)
    active = [r for r in repos if eligible(r)]
    result = {str(r["id"]): r for r in active}
    ensure(len(result) == len(active))
    require_coverage(result, sum(r["private"] is True for r in active))
    ensure(result[pilot]["private"] is True)
    return result


def main():
    pilot, app, profiles = contract()
    rollout = os.environ.get("ROLLOUT") == "enabled"
    apply = os.environ.get("MODE") == "apply"
    projects = targets(pilot, rollout)
    if pilot not in profiles:
        raise ValueError("Missing pilot profile")
    if rollout:
        reconcile(projects[pilot], app, profiles[pilot], False)
    verified = unmapped = 0
    for key, project in projects.items():
        if key not in profiles and "*" not in profiles:
            unmapped += 1
            continue
        try:
            reconcile(project, app, bindings_for(profiles, key), apply)
            verified += 1
        except ERRORS:
            continue
    ensure(projects.keys() == targets(pilot, rollout).keys())
    print(json.dumps({"verified": verified, "total": len(projects), "unmapped": unmapped,
                      "unverified": len(projects) - verified - unmapped}))
    return int(verified != len(projects))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ERRORS:
        sys.exit("Check administrative access, inventory, pilot and ruleset evidence")
