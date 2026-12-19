"""Install an additive ruleset only after publisher proof on a real PR."""

import json
import os
import sys
from urllib.parse import quote

from classify_pr import classified
from governance import baseline
from publish_governance import ERRORS, api, bindings_for, contract, identity_for, pages
from sync_labels import OWNER, eligible, repositories, require_coverage, target_owner


class ReconcileBlocked(ValueError):
    """A known precondition, safe to include in a public Actions log."""


def ensure(condition, reason="rollout_precondition_failed"):
    if not condition:
        raise ReconcileBlocked(reason)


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
    ensure(saved["id"] == identifier, "ruleset_identity_mismatch")
    for field in ("name", "target", "enforcement", "conditions", "bypass_actors"):
        ensure(saved[field] == desired[field], f"ruleset_{field}_mismatch")
    ensure(rules_match(saved, desired), "configured_rules_mismatch")
    branch = quote(project["default_branch"], safe="")
    effective = pages(f"{repo}/rules/branches/{branch}")
    owned = [r for r in effective if r.get("ruleset_id") == identifier]
    ensure(rules_match({"rules": owned}, desired), "effective_branch_rules_mismatch")
    current = api(repo)
    ensure(current["id"] == project["id"] and current["default_branch"] == project["default_branch"], "repository_or_default_branch_changed")


def proof(repo, project, app, bindings):
    pulls = pages(f"{repo}/pulls?state=open")
    candidates = [p for p in pulls if p["base"]["ref"] == project["default_branch"] and not p["draft"]]
    proofs = json.loads(os.environ["PROOFS"])
    ensure(isinstance(proofs, list), "invalid_publisher_proof")
    verified = [p for p in candidates if identity_for(project, p, app, bindings) in proofs]
    ensure(bool(verified), "missing_current_publisher_proof")
    pr = verified[0]
    head = pr["head"]["sha"]
    ensure(pr["head"]["repo"]["id"] == project["id"], "pr_head_repository_mismatch")
    current = api(f"{repo}/pulls/{pr['number']}")
    ensure(current["title"] == pr["title"] and classified(current), "pr_classification_changed")
    ensure(current["head"]["repo"]["id"] == project["id"], "pr_head_repository_mismatch")
    ensure(current["base"]["ref"] == project["default_branch"], "pr_target_changed")
    ensure(current["state"] == "open" and current["head"]["sha"] == head, "pr_state_or_head_changed")
    ensure(current["base"]["sha"] == pr["base"]["sha"] and not current["draft"], "pr_base_or_draft_state_changed")


def reconcile(project, app, bindings, apply):
    repo = f"repos/{target_owner()}/{project['name']}"
    desired = baseline(app)
    existing = pages(f"{repo}/rulesets?includes_parents=true")
    managed = [r for r in existing if r["name"] == desired["name"]]
    ensure(len(managed) <= 1, "multiple_managed_rulesets")
    if not managed:
        ensure(apply, "managed_ruleset_missing")
        live = api(repo)
        ensure(live["id"] == project["id"] and live["allow_squash_merge"], "repository_or_merge_method_mismatch")
        proof(repo, project, app, bindings)
        current = api(repo)
        ensure(current["id"] == project["id"] and current["default_branch"] == project["default_branch"], "repository_or_default_branch_changed")
        if target_owner() != OWNER:
            ensure(eligible(current) and current["name"] == project["name"], "repository_no_longer_eligible")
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


def report(project, status, reason):
    # Names of private repositories do not belong in public workflow logs.
    branch = project["default_branch"] if project.get("private") is False else None
    print(json.dumps({"repository_id": project["id"], "branch": branch,
                      "status": status, "reason": reason}))


def main():
    pilot, app, profiles = contract()
    rollout = os.environ.get("ROLLOUT") == "enabled"
    apply = os.environ.get("MODE") == "apply"
    projects = targets(pilot, rollout)
    if pilot not in profiles:
        raise ValueError("Missing pilot profile")
    if rollout:
        try:
            reconcile(projects[pilot], app, profiles[pilot], False)
        except ReconcileBlocked as error:
            report(projects[pilot], "unverified", str(error))
            raise
        except ERRORS:
            report(projects[pilot], "unverified", "api_or_evidence_unavailable")
            raise
    verified = unmapped = 0
    for key, project in projects.items():
        if key not in profiles and "*" not in profiles:
            unmapped += 1
            report(project, "unmapped", "ci_profile_missing")
            continue
        try:
            reconcile(project, app, bindings_for(profiles, key), apply)
            verified += 1
            report(project, "verified", "effective_rules_match")
        except ReconcileBlocked as error:
            report(project, "unverified", str(error))
        except ERRORS:
            report(project, "unverified", "api_or_evidence_unavailable")
    ensure(projects.keys() == targets(pilot, rollout).keys())
    print(json.dumps({"verified": verified, "total": len(projects), "unmapped": unmapped,
                      "unverified": len(projects) - verified - unmapped}))
    return int(verified != len(projects))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ERRORS:
        sys.exit("Check administrative access, inventory, pilot and ruleset evidence")
