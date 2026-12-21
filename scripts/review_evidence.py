"""Interpret PR Shepherd code-review observations offline, without deciding readiness."""

import re

from sdk_policy import hosted_bot_reviews as bots

PROVIDERS = {"codex": bots.CODEX, "coderabbit": bots.RABBIT}
SHA = re.compile("[0-9a-f]{40}")
CODEX = "<!-- codex-pull-request-review-summary -->"
RABBIT = "<!-- coderabbit-ai-generated:v1 -->"
RABBIT_SUMMARY = "<!-- This is an auto-generated comment: summarize by coderabbit.ai -->"
RABBIT_REPLY = "<!-- This is an auto-generated reply by CodeRabbit -->"
RABBIT_STATUSES = {
    "> ## reviews paused": "paused",
    "<!-- this is an auto-generated comment: review paused by coderabbit.ai -->": "paused",
    "> ## review skipped": "skipped",
    "> ## review in progress": "pending",
    "> ## review failed": "failed",
    "<!-- this is an auto-generated comment: review in progress by coderabbit.ai -->": "pending",
    "<!-- this is an auto-generated comment: review failed by coderabbit.ai -->": "failed",
    "<!-- this is an auto-generated comment: rate limited by coderabbit.ai -->": "limited",
}


def codex(body):
    state = bots.metadata(body, "codex-review-state:v1 ")["code_review"]
    status = state["status"]
    if status in ("rate_limited", "usage_limit_exceeded"):
        status = "limited"
    if status not in ("completed", "failed", "skipped", "limited", "pending"):
        return {"outcome": "unknown status"}
    unresolved = state.get("has_unresolved_findings")
    if status == "completed":
        bots.require(type(unresolved) is bool and type(state.get("has_any_findings")) is bool,
                     "missing findings state")
        bots.require(not unresolved or state["has_any_findings"], "contradictory findings")
    return {"outcome": status, "commit": state["commit_sha"], "unresolved_findings": unresolved}


def run_submissions(run, rows):
    if "started_at" not in run and "completed_at" not in run:
        return rows
    start = bots.timestamp(run, "started_at")
    end = bots.timestamp(run, "completed_at")
    return [row for row in rows if start <= bots.timestamp(row, "submitted_at") <= end]


def rabbit_review(subject, commit):
    prefix = f"https://github.com/{subject['repository']}/pull/{subject['pr']}#pullrequestreview-"
    matches = [r for r in subject.get("reviews", []) if r["user"]["login"] == bots.RABBIT
               and r["commit_id"] == commit and r["state"] == "COMMENTED"]
    for row in matches:
        bots.actor(row, bots.RABBIT)
    # review() has already rejected unsuccessful and untrusted runs.
    run = bots.one(subject.get("rabbit_checks", []), "CodeRabbit run")
    bots.require(len({r["id"] for r in matches}) == len(matches), "duplicate submission")
    eligible = run_submissions(run, matches)
    bots.require(eligible, "missing CodeRabbit submission")
    for row in eligible:
        bots.require(row["url"] == prefix + str(row["id"]), "wrong review subject")
        bots.require(row["body"].splitlines()[:1] == [RABBIT], "missing review envelope")
    return eligible[-1]["url"]  # Complete inventory is oldest first.


def rabbit_run(subject):
    if not subject.get("rabbit_checks"):
        return None
    run = bots.one(subject["rabbit_checks"], "CodeRabbit run")
    bots.require(run["app"] == 347564 and run["head_sha"] == subject["head"], "wrong run")
    if run["status"] != "completed":
        return "pending"
    if run["conclusion"] == "skipped":
        return "paused" if run.get("title") == "Review paused" else "skipped"
    if "limit" in (run.get("title") or "").lower():
        return "limited"
    return None if run["conclusion"] == "success" else "failed"


def rabbit(subject, body):
    # Provider notices lead the comment, before any review prose or quoted examples.
    preamble = [line for line in body.splitlines()[1:] if line.strip()]
    if preamble[:1] == [RABBIT_SUMMARY]:
        preamble = preamble[1:]
    if preamble:
        status = RABBIT_STATUSES.get(preamble[0].lower())
        if status:
            return {"outcome": status}
        if (preamble[0] == RABBIT_REPLY and len(preamble) > 1
                and preamble[1].startswith("Your included review limit is currently reached")):
            return {"outcome": "limited"}
    if "final_review_risk_coverage:" not in body:
        return {"outcome": "no review marker"}
    state = bots.metadata(body, "final_review_risk_coverage:")
    commit = state["sourceCommitId"]
    bots.require(state["kind"] == "reviewed" and state["coveredCommitId"] == commit,
                 "unconfirmed CodeRabbit coverage")
    result = {"outcome": "completed", "commit": commit}
    if "Reviewing files that changed" in body:
        base = subject["base"]
        bots.require(SHA.fullmatch(base), "invalid PR base")
        span = f"Reviewing files that changed from the base of the PR and between {base} and {commit}."
        lines = [line.removeprefix("> ") for line in body.splitlines()]
        bots.require(body.count("Reviewing files that changed") == 1 and span in lines,
                     "contradictory review range")
    elif commit == subject["head"]:
        result["submission"] = rabbit_review(subject, commit)
    else:
        result["outcome"] = "older coverage marker"
    return result


def interpret(subject, provider, body):
    if provider == "codex":
        if body.startswith("You have reached your Codex usage limits for code reviews"):
            return {"outcome": "limited"}
        if body.startswith(CODEX + "\n"):
            return codex(body)
    if provider == "coderabbit" and body.startswith(RABBIT + "\n"):
        return rabbit(subject, body)
    return {"outcome": "no review marker"}


def observation(subject, provider, comment):
    bots.actor(comment, PROVIDERS[provider])
    prefix = f"https://github.com/{subject['repository']}/pull/{subject['pr']}#issuecomment-"
    bots.require(comment["url"] == prefix + str(comment["id"]), "wrong review subject")
    result = interpret(subject, provider, comment["body"].replace("\r\n", "\n"))
    if "commit" in result:
        bots.require(SHA.fullmatch(result["commit"]), "invalid commit")
        result["revision"] = "current" if result["commit"] == subject["head"] else "stale"
    return dict(result, source=comment["url"])


def reconcile(events):
    attempts = [e for e in events if e["outcome"] not in ("no review marker", "limited")]
    limits = [e["source"] for e in events if e["outcome"] == "limited"]
    if not attempts:
        return {"outcome": "limited" if limits else "missing", "limit_notices": limits}
    if len(attempts) != 1:
        return {"outcome": "ambiguous", "events": attempts}
    result = attempts[0]
    if limits:
        result["limit_notices"] = limits
    return result


def review(subject, provider):
    if provider not in PROVIDERS:
        return {"outcome": "unsupported provider"}
    try:
        rows = [row for row in subject.get("comments", [])
                if row["user"]["login"] == PROVIDERS[provider]]
        if provider == "coderabbit" and (reason := rabbit_run(subject)):
            return {"outcome": reason, "revision": "current", "commit": subject["head"]}
        events = [observation(subject, provider, row) for row in rows]
        return reconcile(events)
    except (KeyError, ValueError, TypeError, AttributeError):
        return {"outcome": "invalid or untrusted evidence"}


def coverage(subject):
    providers = subject.get("required_reviews", [])
    if not isinstance(providers, list) or not all(isinstance(p, str) and p.strip() for p in providers):
        return {"status": "unresolved", "reviews": {}, "reason": "invalid required reviews"}
    if len(set(providers)) != len(providers):
        return {"status": "unresolved", "reviews": {}, "reason": "duplicate required reviews"}
    reviews = {name: review(subject, name) for name in providers}
    covered = bool(reviews) and all(
        row["outcome"] == "completed" and row.get("revision") == "current"
        for row in reviews.values()
    )
    return {"status": "covered" if covered else "unresolved", "reviews": reviews}
