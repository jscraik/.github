"""Trusted publisher policy. Never import or execute code from the candidate."""
import hashlib
import json
import re

from pr_review_risk import committed_review_requirement

REPO = "jscraik/skills-sdk"
REPO_ID = 1345531189
BASE = "codex/readiness-pilot-235"
HEAD = "codex/readiness-probe-235"
APP = 6231130
CHECK = "governance/readiness"
BOTS = {"coderabbitai[bot]", "chatgpt-codex-connector[bot]"}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(value):
    require(re.fullmatch("[0-9a-f]{40}", value) and value != "0" * 40, "invalid revision")
    return value


def subject(pr):
    require(pr["state"] == "open" and pr["draft"] is False and pr["mergeable"] is True, "PR unavailable")
    require(pr["auto_merge"] is None, "auto-merge must be off")
    for key, ref in (("base", BASE), ("head", HEAD)):
        side = pr[key]
        require(side["repo"]["id"] == REPO_ID and side["repo"]["full_name"] == REPO, "repository")
        require(side["ref"] == ref, "outside pilot")
    require(type(pr["number"]) is int and pr["number"] > 0, "number")
    return {"repo": REPO, "repository_id": REPO_ID, "pr": pr["number"], "base_ref": BASE, "head_ref": HEAD,
            "base": sha(pr["base"]["sha"]), "head": sha(pr["head"]["sha"]), "merge": sha(pr["merge_commit_sha"])}


def authorization(s):
    return f"publish check only {s['repo']}#{s['pr']} base={s['base']} head={s['head']} test={s['merge']}"


def tree(data, oid):
    require(data["truncated"] is False and data["sha"] == sha(oid), "incomplete tree")
    entries = {}
    for item in data["tree"]:
        require(item["type"] in {"blob", "tree", "commit"}, "entry type")
        if item["type"] == "tree":
            continue
        path = item["path"]
        require(path not in entries, "duplicate path")
        entries[path] = (item["mode"], sha(item["sha"]))
    return entries


def risk(before, after):
    empty = ("000000", None)
    records = [{"path": p, "old_mode": before.get(p, empty)[0], "new_mode": after.get(p, empty)[0]}
               for p in sorted(before.keys() | after.keys()) if before.get(p) != after.get(p)]
    require(records, "empty diff")
    return committed_review_requirement(records)


def clearance(reviews, head, providers=None):
    latest = {}
    outstanding = set()
    for review in reviews:
        actor = review["user"]
        login = actor["login"]
        state = review["state"]
        require(state in {"COMMENTED", "APPROVED", "DISMISSED", "CHANGES_REQUESTED"}, "unknown review")
        # GitHub lists reviews chronologically. A comment cannot clear a request.
        if state == "CHANGES_REQUESTED" or (state == "APPROVED" and outstanding):
            require(type(actor.get("id")) is int and actor["id"] > 0, "missing reviewer identity")
        if state == "CHANGES_REQUESTED":
            outstanding.add(actor["id"])
        elif state == "APPROVED" and outstanding:
            outstanding.discard(actor["id"])
        if login in BOTS:
            require(actor["type"] == "Bot", "review identity")
            latest[login] = review
    require(not outstanding, "outstanding review")
    return qualifying(latest, head, providers)


def qualifying(latest, head, providers=None):
    ids = {}
    if providers is not None:
        require(set(providers) == BOTS, "unexpected provider")
        ids.update(providers)
    for login, review in latest.items():
        if review["state"] == "DISMISSED":
            ids.pop(login, None)
            continue
        revision = sha(review["commit_id"])
        if revision != head:
            require(head not in review["body"], "conflicting review revision")
            continue
        allowed = {f"Reviewed {revision}: no findings", f"No findings for {revision}."}
        # An empty comment supplies no verdict. Preserve independently verified
        # evidence, but never let it override conflicting current review text.
        if login in ids and review["state"] == "COMMENTED" and not review["body"].strip():
            continue
        require(review["body"].strip() in allowed, "no explicit clearance")
        ids.setdefault(login, review["id"])
    return ids


def check_comments(comments, head):
    for comment in comments:
        login = comment["user"]["login"]
        if login not in BOTS:
            continue
        require(comment["user"]["type"] == "Bot", "comment identity")
        body = comment["body"].strip()
        if login == "coderabbitai[bot]" and body.startswith(
                "<!-- coderabbit-ai-generated:v1 -->\n\n"
                "<!-- This is an auto-generated comment: summarize by coderabbit.ai -->"):
            require("actionable-findings" not in body and "Review comments" not in body, "review findings")
            continue
        require(login == "chatgpt-codex-connector[bot]", "unclassified comment")
        check_summary(body, head)


def check_summary(body, head):
    lines = body.splitlines()
    require(lines[0] == "<!-- codex-pull-request-review-summary -->", "unknown summary")
    match = re.fullmatch(r"<!-- codex-review-state:v1 (.+) -->", lines[1])
    require(match is not None and body.count("codex-review-state:") == 1, "ambiguous summary")
    state = json.loads(match[1])
    require(set(state) == {"code_review", "security_review"}, "summary lanes")
    for name, lane in state.items():
        require(lane["commit_sha"] == head and lane["status"] == "completed", "summary stale")
        for flag in ("has_any_findings", "has_unresolved_findings"):
            require(lane[flag] is False or (name == "security_review" and lane[flag] is None), "findings")


def assessment(s, before, after, reviews, threads, providers=None):
    require(threads["pageInfo"]["hasNextPage"] is False, "incomplete threads")
    require(all(t["isResolved"] is True for t in threads["nodes"]), "open thread")
    policy = risk(before, after)
    ids = clearance(reviews, s["head"], providers)
    return {"reviews": ids, "risk": policy["risk_tier"], "required": policy["required_bot_review_count"]}


def receipt(s, grant, before, after, reviews, threads, run, providers=None):
    require(grant == authorization(s), "missing or stale authorization")
    require(isinstance(run, str) and re.fullmatch("[1-9][0-9]*", run), "workflow run")
    report = assessment(s, before, after, reviews, threads, providers)
    require(len(report["reviews"]) >= report["required"], "review quorum")
    return {"schema": "hosted-readiness/v2", "subject": s, "authorization": grant,
            **report, "run": run, "result": "pass", "merge_authorized": False}


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
