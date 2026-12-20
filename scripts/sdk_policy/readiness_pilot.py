"""Read-only GitHub evidence collection for the isolated SDK pilot."""
import json
import os
import subprocess
from urllib.parse import quote

import hosted_bot_reviews
import hosted_readiness as gate

QUERY = """query($n:Int!) { repository(owner:"jscraik",name:"skills-sdk") {
pullRequest(number:$n) { baseRefOid headRefOid mergeStateStatus reviewDecision
reviewThreads(first:100) { pageInfo { hasNextPage } nodes { isResolved } }
}}}"""


def github(*args, status=False):
    env = os.environ.copy()
    token = env.pop("SDK_STATUS_TOKEN", None)
    if status and token is not None:
        gate.require(bool(token), "missing status reader")
        env["GH_TOKEN"] = token
    result = subprocess.run(["gh", "api", "--hostname", "github.com", *args],
                            check=True, capture_output=True, timeout=45, env=env)
    return json.loads(result.stdout)


def get(path):
    return github("--method", "GET", f"repos/{gate.REPO}/{path}")


def current(number):
    s = gate.subject(get(f"pulls/{number}"))
    gate.require(number == s["pr"], "PR mismatch")
    for key in ("base", "head"):
        ref = get("git/ref/heads/" + s[key + "_ref"])
        gate.require(ref["object"]["sha"] == s[key], "branch moved")
    parents = get("git/commits/" + s["merge"])["parents"]
    gate.require([p["sha"] for p in parents] == [s["base"], s["head"]], "stale test merge")
    compare = get(f"compare/{s['base']}...{s['head']}?per_page=1")
    gate.require(compare["status"] == "ahead" and compare["merge_base_commit"]["sha"] == s["base"], "behind")
    return s


def graph(s):
    raw = github("graphql", "-f", "query=" + QUERY, "-F", f"n={s['pr']}")
    gate.require(not raw.get("errors"), "partial GraphQL response")
    pr = raw["data"]["repository"]["pullRequest"]
    gate.require(pr["baseRefOid"] == s["base"] and pr["headRefOid"] == s["head"], "revision drift")
    gate.require(pr["reviewDecision"] in (None, "APPROVED"), "review decision")
    return pr


def files(oid):
    commit = get("git/commits/" + oid)
    gate.require(commit["sha"] == oid, "commit")
    root = gate.sha(commit["tree"]["sha"])
    return gate.tree(get(f"git/trees/{root}?recursive=1"), root)


def inputs(s):
    prefix = f"pulls/{s['pr']}"
    reviews = get(prefix + "/reviews?per_page=100")
    gate.require(len(reviews) < 100, "review overflow")
    comments = get(f"issues/{s['pr']}/comments?per_page=100")
    gate.require(len(comments) < 100, "comment overflow")
    evidence = provider_reviews(s, comments)
    return files(s["base"]), files(s["head"]), reviews, graph(s)["reviewThreads"], evidence


def provider_reviews(s, comments):
    issue = f"issues/{s['pr']}"
    reactions = get(issue + "/reactions?per_page=100")
    gate.require(len(reactions) < 100, "reaction overflow")
    response = get(f"commits/{s['head']}/check-runs?filter=latest&per_page=100")
    rows = response["check_runs"]
    gate.require(response["total_count"] == len(rows) < 100, "check overflow")
    return hosted_bot_reviews.verified(s, comments, reactions, rows)


def evidence(s, grant, run):
    before, after, reviews, threads, providers = inputs(s)
    return gate.receipt(s, grant, before, after, reviews, threads, run, providers)


def preflight(number):
    s = current(number)
    rule = ruleset()
    report = gate.assessment(s, *inputs(s))
    gate.require(current(number) == s and ruleset() == rule, "changed")
    return {"subject": s, "ruleset": rule, "eligible": len(report["reviews"]) >= report["required"], **report}


def protection(rules):
    expected = ["deletion", "non_fast_forward", "pull_request", "required_status_checks"]
    gate.require(sorted(r["type"] for r in rules) == expected, "unexpected rules")
    params = {r["type"]: r.get("parameters") for r in rules}
    pr = params["pull_request"]
    gate.require(not pr.get("required_reviewers") and not pr.get("require_extra_approval_for_unattributed_changes"),
                 "additional approvals")
    gate.require(pr["required_approving_review_count"] == 0 and not pr["require_code_owner_review"]
                 and not pr["require_last_push_approval"] and pr["required_review_thread_resolution"], "PR settings")
    checks = params["required_status_checks"]
    gate.require(checks.get("do_not_enforce_on_create", False) is False, "creation exemption")
    gate.require(checks["strict_required_status_checks_policy"] is True, "loose")
    gate.require(checks["required_status_checks"] == [{"context": gate.CHECK, "integration_id": gate.APP}], "source")


def ruleset(*, audited_revision=None):
    rules = get("rules/branches/" + quote(gate.BASE, safe=""))
    protection(rules)
    ids = {rule["ruleset_id"] for rule in rules}
    gate.require(len(ids) == 1, "multiple rulesets")
    rule_id = ids.pop()
    gate.require(rule_id == 30025738, "unexpected pilot ruleset")
    rule = get(f"rulesets/{rule_id}")
    gate.require(rule["id"] == rule_id and rule["enforcement"] == "active", "inactive pilot")
    if audited_revision is None:
        gate.require(rule.get("bypass_actors") == [], "bypass")
    else:
        # GitHub hides the bypass list from the publisher. Match the exact
        # version read by the protected audit job in this workflow run.
        gate.require(bool(audited_revision) and rule["updated_at"] == audited_revision
                     and rule.get("bypass_actors", []) == [], "missing or stale audit")
    gate.require(rule["conditions"] == {"ref_name": {"include": ["refs/heads/" + gate.BASE], "exclude": []}}, "scope")
    protection(rule["rules"])
    return rule["id"]


def check_runs(oid):
    response = get(f"commits/{oid}/check-runs?filter=latest&per_page=100")
    rows = response["check_runs"]
    gate.require(response["total_count"] == len(rows) < 100, "incomplete check list")
    return [r for r in rows if r["name"] == gate.CHECK]


def runs(oid):
    rows = check_runs(oid)
    statuses = github("--method", "GET", f"repos/{gate.REPO}/commits/{oid}/status?per_page=100", status=True)
    gate.require(statuses["total_count"] == len(statuses["statuses"]) < 100, "status overflow")
    gate.require(all(r["context"] != gate.CHECK for r in statuses["statuses"]), "ambiguous status")
    return rows


def missing(number):
    s = current(number)
    rule = ruleset()
    pr = graph(s)
    threads = pr["reviewThreads"]
    gate.require(not threads["pageInfo"]["hasNextPage"] and all(t["isResolved"] for t in threads["nodes"]), "threads")
    gate.require(pr["mergeStateStatus"] == "BLOCKED", "GitHub did not report blocked")
    gate.require(not runs(s["head"]) and not runs(s["merge"]), "check already present")
    gate.require(current(number) == s and ruleset() == rule, "pilot changed")
    return {"subject": s, "ruleset": rule, "github": "BLOCKED", "missing": gate.CHECK}
