"""Read effective default-branch controls and render the shared ruleset for review."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from sync_labels import OWNER, eligible, github, repositories, require_coverage, rows, target_owner

CHECKS = ("governance/ci", "governance/review", "governance/labels")
FLAGS = ("deletion", "non_fast_forward", "required_signatures", "required_linear_history")
FIELDS = """
    id name owner{login} isPrivate isFork isArchived isDisabled
    defaultBranchRef{name target{oid}
     branchProtectionRule{allowsForcePushes allowsDeletions requiresCommitSignatures
      requiresLinearHistory requiresApprovingReviews requiresConversationResolution
      requiresStatusChecks requiresStrictStatusChecks requiredStatusChecks{context app{databaseId}}}
     rules(first:100){pageInfo{hasNextPage} nodes{type parameters{
      ... on PullRequestParameters{requiredReviewThreadResolution}
      ... on RequiredStatusChecksParameters{strictRequiredStatusChecksPolicy
       requiredStatusChecks{context integrationId}}
     }}}
    }
"""
QUERY = """
query($endCursor:String){
 viewer{login}
 user(login:"jscraik"){
  repositories(first:30,after:$endCursor,ownerAffiliations:OWNER){
   totalCount pageInfo{hasNextPage endCursor}
   nodes{""" + FIELDS + """}
  }
 }
}
"""


def baseline(app):
    if type(app) is not int or app <= 0:
        raise ValueError("Missing publisher")
    rules = [{"type": name} for name in FLAGS]
    rules.append({"type": "pull_request", "parameters": {
        "required_approving_review_count": 0, "required_review_thread_resolution": True,
        "dismiss_stale_reviews_on_push": False, "require_code_owner_review": False,
        "require_last_push_approval": False}})
    rules.append({"type": "required_status_checks", "parameters": {
        "strict_required_status_checks_policy": True,
        "required_status_checks": [{"context": c, "integration_id": app} for c in CHECKS]}})
    return {"name": "Shared default branch", "target": "branch", "enforcement": "active",
            "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
            "bypass_actors": [], "rules": rules}


def stack_plan(app, branches):
    """Additional exact targets only. Keep the default ruleset unchanged."""
    plan = baseline(app)
    if not branches:
        raise ValueError("Specify a stack base")
    for branch in branches:
        subprocess.run(["git", "check-ref-format", "refs/heads/" + branch], check=True)
        if any(c in branch for c in "{}!,"):
            raise ValueError("Expected a literal target")
    plan["conditions"]["ref_name"]["include"] = ["refs/heads/" + b for b in sorted(set(branches))]
    plan["name"] = "Stack audit"
    status = plan["rules"][-1]
    status["parameters"]["required_status_checks"] = [
        {"context": name, "integration_id": app} for name in ("governance/ci", "governance/osv")]
    plan["rules"] = [plan["rules"][-2], status]
    return plan


def stack_rules(app, branches, merger):
    if type(merger) is not int or merger <= 0 or merger == app:
        raise ValueError("A distinct merge App is required")
    checks = stack_plan(app, branches)
    guard = dict(checks, name="Stack merge authority", rules=[{"type": "update"}],
                 bypass_actors=[{"actor_type": "Integration", "actor_id": merger,
                                 "bypass_mode": "pull_request"}])
    return {"authority": guard, "checks": checks}


def classic_controls(rule):
    if not rule:
        return set()
    values = {
        "deletion": rule["allowsDeletions"] is False,
        "non_fast_forward": rule["allowsForcePushes"] is False,
        "required_signatures": rule["requiresCommitSignatures"],
        "required_linear_history": rule["requiresLinearHistory"],
        "pull_request": rule["requiresApprovingReviews"],
        "threads": rule["requiresConversationResolution"],
    }
    return {key for key, value in values.items() if value is True}


def classic_checks(rule, app):
    if not rule or not rule["requiresStatusChecks"] or not rule["requiresStrictStatusChecks"]:
        return set()
    return {c["context"] for c in rule["requiredStatusChecks"]
            if app and (c["app"] or {}).get("databaseId") == app}


def controls(branch, app):
    if branch["rules"]["pageInfo"]["hasNextPage"]:
        raise ValueError("Incomplete rule inventory")
    classic = branch["branchProtectionRule"]
    found = classic_controls(classic) | (classic_checks(classic, app) & set(CHECKS))
    for rule in branch["rules"]["nodes"]:
        kind = rule["type"].lower()
        found.add(kind)
        params = rule["parameters"] or {}
        if kind == "pull_request" and params["requiredReviewThreadResolution"]:
            found.add("threads")
        if kind == "required_status_checks" and params["strictRequiredStatusChecksPolicy"]:
            found.update(c["context"] for c in params["requiredStatusChecks"]
                         if c["context"] in CHECKS and app and c["integrationId"] == app)
    return found


def active(repo):
    return eligible({"id": repo.get("databaseId"), "name": repo["name"],
                     "owner": repo["owner"], "fork": repo["isFork"],
                     "archived": repo["isArchived"], "disabled": repo["isDisabled"]})


def inventory(pages):
    repos = {}
    count = pages[0]["data"]["user"]["repositories"]["totalCount"]
    for page in pages:
        data = page["data"]
        connection = data["user"]["repositories"]
        if page.get("errors") or data["viewer"]["login"] != OWNER or connection["totalCount"] != count:
            raise ValueError("Invalid inventory")
        for repo in connection["nodes"]:
            if repo["id"] in repos or type(repo["isPrivate"]) is not bool:
                raise ValueError("Invalid repository")
            repos[repo["id"]] = repo
    if len(repos) != count or connection["pageInfo"]["hasNextPage"]:
        raise ValueError("Incomplete inventory")
    return [r for r in repos.values() if active(r)]


def observation(repo, app):
    branch = repo["defaultBranchRef"]
    result = {"repository": repo["name"], "private": repo["isPrivate"]}
    if not branch:
        return dict(result, missing=["default_branch"])
    wanted = {*FLAGS, "pull_request", "threads"}
    if app:
        wanted.update(CHECKS)
    missing = wanted - controls(branch, app)
    return dict(result, branch=branch["name"], head=branch["target"]["oid"], missing=sorted(missing))


def audit(pages, app, details):
    return report(inventory(pages), app, details)


def organization_projects():
    def get(path):
        return json.loads(github("api", path))

    if get("user")["login"].lower() != OWNER:
        raise ValueError("Unexpected actor")
    projects = {}
    query = "query($id:ID!){ node(id:$id){ ... on Repository {" + FIELDS + "} } }"
    for repo in repositories(get, rows, page_size=True):
        if not eligible(repo):
            continue
        key = str(repo["id"])
        response = json.loads(github("api", "graphql", "-f", "query=" + query,
                                     "-f", "id=" + repo["node_id"]))
        node = response["data"]["node"]
        if (response.get("errors") or key in projects or node["id"] != repo["node_id"]
                or node["name"] != repo["name"] or type(node["isPrivate"]) is not bool
                or not active(dict(node, databaseId=key))):
            raise ValueError("Invalid organization inventory")
        projects[key] = node
    require_coverage(projects, sum(r["isPrivate"] for r in projects.values()))
    return list(projects.values())


def report(active_repos, app, details):
    private = sum(r["isPrivate"] for r in active_repos)
    if target_owner() == OWNER and (private < 9 or len(active_repos) < 23):
        raise ValueError("Below inventory floor")
    rows = [observation(r, app) for r in active_repos]
    missing = sum(bool(r["missing"]) for r in rows)
    report = {"schema": 1, "active": len(rows), "private": private, "drift": missing,
              "status": "drift" if missing else "configured"}
    if not app:
        report.update(status="unknown", action="supply verified publisher App ID")
    if details:
        report["projects"] = rows
    return report


def approval_audit(subject):
    from review_evidence import PROVIDERS

    if "required_approvers" not in subject:
        return {"status": "unknown"}
    if not isinstance(subject["required_approvers"], list):
        raise ValueError("Expected named approvers")
    names = {value.casefold() for value in subject["required_approvers"]}
    conflicts = [login for key, login in PROVIDERS.items()
                 if names.intersection({key, login, login.removesuffix("[bot]")})]
    return {"status": "incompatible" if conflicts else "consistent",
            "findings_only_approvers": conflicts}


def observed(subject, field, allowed):
    record = subject.get(field, {})
    if record.get("head") != subject["head"]:
        return "stale" if record else "unknown"
    if field == "maintainer_approval" and record.get("status") == "approved":
        if record.get("actor_type") != "User" or record.get("verified_maintainer") is not True:
            return "unverified"
    return record["status"] if record.get("status") in allowed else "unknown"


def changes_requested(subject):
    pending = set()
    for row in subject.get("reviews", []):
        if row["commit_id"] != subject["head"]:
            continue
        reviewer = (row.get("user") or {}).get("id")
        if row["state"] == "CHANGES_REQUESTED":
            if type(reviewer) is not int or reviewer <= 0:
                return True
            pending.add(reviewer)
        elif row["state"] == "APPROVED" and type(reviewer) is int:
            pending.discard(reviewer)
    return bool(pending)


def thread_status(subject):
    threads = subject.get("threads")
    if not isinstance(threads, dict) or not threads.get("head"):
        return "unknown"
    if threads["head"] != subject["head"]:
        return "stale"
    count, total = threads.get("open"), threads.get("total")
    if type(count) is not int or type(total) is not int or not 0 <= count <= total:
        return "unknown"
    return "open" if count else "resolved"


def findings(subject, coverage):
    status = observed(subject, "blocking_findings", ("open", "clear"))
    threads = thread_status(subject)
    if status == "open" or changes_requested(subject) or threads == "open":
        return "open"
    if any(row.get("unresolved_findings") is True and row.get("revision") == "current"
           for result in coverage["reviews"].values() for row in (result, *result.get("events", ()))):
        return "unverified"
    return status if threads == "resolved" else threads


def approval(subject):
    if "maintainer_approval" in subject:
        return observed(subject, "maintainer_approval", ("approved", "pending", "declined"))
    if subject.get("review_inventory_head") != subject["head"] or "reviews" not in subject:
        return "unknown"
    for row in subject["reviews"]:
        if row["state"] == "APPROVED" and row["commit_id"] == subject["head"] and row["user"]["type"] == "User":
            return "unverified"
    return "none"


def review_report(subject):
    from review_evidence import SHA, coverage

    if not SHA.fullmatch(subject["head"]):
        raise ValueError("Expected full head SHA")
    identity = {key: subject[key] for key in ("repository", "branch", "pr", "head")}
    result = coverage(subject)
    return {**identity, "approval_rules": approval_audit(subject),
            "ci": observed(subject, "ci", ("passed", "failed", "pending")),
            "review_coverage": result, "threads": subject.get("threads"),
            "blocking_findings": findings(subject, result),
            "maintainer_approval": approval(subject)}


def execute(args):
    if getattr(args, "review_snapshot", None):
        if args.plan or args.stack_base or os.getenv("GITHUB_ACTIONS"):
            raise ValueError("Local report only")
        subjects = json.loads(args.review_snapshot.read_text(encoding="utf-8"))
        if not isinstance(subjects, list) or not subjects:
            raise ValueError("Missing review subjects")
        return {"status": "report_only", "branches": [review_report(s) for s in subjects]}
    if getattr(args, "stack_base", None):
        if not args.plan:
            raise ValueError("Stack plans are read only")
        return stack_rules(args.app_id, args.stack_base, args.merge_app_id)
    if args.plan:
        return baseline(args.app_id)
    if args.app_id is not None and args.app_id <= 0:
        raise ValueError("Invalid publisher")
    if target_owner() != OWNER:
        return report(organization_projects(), args.app_id, args.details and not os.getenv("GITHUB_ACTIONS"))
    raw = github("api", "graphql", "--paginate", "--slurp", "-f", "query=" + QUERY)
    return audit(json.loads(raw), args.app_id, args.details and not os.getenv("GITHUB_ACTIONS"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-snapshot", type=Path, help="Audit local PR observations without enforcement")
    parser.add_argument("--app-id", type=int, help="Trusted check publisher's GitHub App ID")
    parser.add_argument("--plan", action="store_true", help="Print proposed ruleset without writing")
    parser.add_argument("--merge-app-id", type=int, help="Separate PR-only merger for stack plans")
    parser.add_argument("--stack-base", action="append", help="Literal stack target for --plan")
    parser.add_argument("--details", action="store_true", help="Include private results locally")
    try:
        result = execute(parser.parse_args())
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        print(json.dumps({"schema": 1, "status": "unknown", "action": "check access and inventory"}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 2 if result.get("status") == "unknown" else int(bool(result.get("drift")))


if __name__ == "__main__":
    sys.exit(main())
