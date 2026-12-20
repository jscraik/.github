"""Authenticate GitHub bot code reviews. Never infer a security clearance."""
import json
import re
from datetime import datetime

RABBIT = "coderabbitai[bot]"
CODEX = "chatgpt-codex-connector[bot]"
ACTORS = {RABBIT: 136622811, CODEX: 199175422}
QUOTA = re.compile(
    r"<!-- coderabbit-ai-generated:v1 -->\n\n<!-- This is an auto-generated reply by CodeRabbit -->\n"
    r"Your included review limit is currently reached under our \[Fair Usage Limits Policy\]"
    r"\(https://docs\.coderabbit\.ai/management/rate-limits#fair-usage-limits-policy\)\. "
    r"Your current included review allowance is based on your included PR review attempts over the past 7 days\. "
    r"This review may still proceed through usage-based billing if eligible\. "
    r"Your next included review will be available in [0-9]{1,5} minutes?\."
)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def one(rows, label):
    require(len(rows) == 1, "missing or ambiguous " + label)
    return rows[0]


def actor(row, name):
    user = row["user"]
    require(user["login"] == name and user["type"] == "Bot" and user["id"] == ACTORS[name], "bot identity")
    require(type(row["id"]) is int and row["id"] > 0, "event identity")


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "duplicate JSON key")
    return dict(pairs)


def metadata(body, key):
    prefix = f"<!-- {key}"
    require(body.count(prefix) == 1, "ambiguous " + key)
    raw = one(re.findall("^" + re.escape(prefix) + r"(\{.*\}) -->$", body, re.M), key)
    return json.loads(raw, object_pairs_hook=unique)


def timestamp(row, field="updated_at"):
    value = datetime.fromisoformat(row[field])
    require(value.tzinfo is not None, "missing timezone")
    return value


def summary_rows(rows, login, prefix):
    selected = [r for r in rows if r["user"]["login"] == login]
    for row in selected:
        actor(row, login)
    summary = one([r for r in selected if r["body"].startswith(prefix)], "provider summary")
    return summary, [r for r in selected if r != summary]


def rabbit_check(s, checks, summary):
    row = one([r for r in checks if r["name"] == "CodeRabbit"], "CodeRabbit check")
    require(row["app"]["id"] == 347564 and row["app"]["slug"] == "coderabbitai", "CodeRabbit App")
    require(row["head_sha"] == s["head"] and row["status"] == "completed", "stale CodeRabbit run")
    require(row["conclusion"] == "success" and row["output"]["title"] == "Finished", "CodeRabbit failed")
    require(row["output"]["summary"].startswith("Result: Success - Review completed\n"), "incomplete review")
    require(timestamp(row, "started_at") <= timestamp(summary) <= timestamp(row, "completed_at"), "review time")
    return row


def rabbit_body(s, body):
    expected = {"sourceCommitId": s["head"], "coveredCommitId": s["head"], "kind": "reviewed"}
    require(metadata(body, "final_review_risk_coverage:") == expected, "CodeRabbit coverage")
    span = f"Reviewing files that changed from the base of the PR and between {s['base']} and {s['head']}."
    require(body.splitlines().count(span) == 1 and body.count("Reviewing files that changed") == 1, "review range")
    for marker in ("recent_review_status", "recent_review", "final_review_risk"):
        for side in ("start", "end"):
            require(body.count(f"<!-- {marker}_{side} -->") == 1, "review section")
    status = body.split("<!-- recent_review_status_start -->")[1].split("<!-- recent_review_status_end -->")[0]
    require(status.strip() == "No actionable comments were generated in the recent review.", "review findings")
    reject = ("actionable-findings", "Review comments", "![Failed]", "review skipped", "review limit reached")
    require(not any(x.lower() in body.lower() for x in reject), "CodeRabbit concerns")


def rabbit(s, comments, checks):
    prefix = "<!-- coderabbit-ai-generated:v1 -->\n\n<!-- This is an auto-generated comment: summarize by coderabbit.ai -->"
    summary, others = summary_rows(comments, RABBIT, prefix)
    rabbit_body(s, summary["body"])
    check = rabbit_check(s, checks, summary)
    for row in others:
        require(QUOTA.fullmatch(row["body"].strip()) and timestamp(row) < timestamp(check, "started_at"),
                "unresolved CodeRabbit notice")
    return {"summary": summary["id"], "check": check["id"], "scope": "code"}


def codex_state(s, body):
    state = metadata(body, "codex-review-state:v1 ")
    require(set(state) == {"code_review", "security_review"}, "summary lanes")
    for lane in state.values():
        require(lane["commit_sha"] == s["head"] and lane["status"] == "completed", "stale Codex lane")
    security = metadata(body, "codex-security-review:v1 ")
    require(security["repository"] == s["repo"] and security["pullRequestNumber"] == s["pr"], "wrong PR")
    require(security["headSha"] == s["head"] and security["status"] == "completed", "stale security lane")
    for flag in ("has_any_findings", "has_unresolved_findings"):
        require(state["code_review"][flag] is False, "code review not clear")
        value = state["security_review"][flag]
        require(value is False or (value is None and security["mergeGateEnabled"] is False), "security unresolved")


CODEX_FOOTER = """<details> <summary>ℹ️ About Codex in GitHub</summary>
<br/>

[Your team has set up Codex to review pull requests in this repo](https://chatgpt.com/codex/cloud/settings/general).
Reviews are triggered when you
- Open a pull request for review
- Mark a draft as ready
- Comment "@codex review".

If Codex has suggestions, it will comment; otherwise it will react with 👍.

Codex can also answer questions or update the PR. Try commenting "@codex address that feedback".
</details>"""


def codex_receipt(s, row):
    lines = row["body"].strip().splitlines()
    require(lines[:5] == ["<!-- codex-review-receipt:v1 -->", "",
                         "Codex Review: Didn't find any major issues. Delightful!", "",
                         "**Reviewed commit:** " + chr(96) + s["head"][:10] + chr(96)], "Codex receipt")
    require(lines[5:6] == [""] and " ".join(" ".join(lines[6:]).split()) == " ".join(CODEX_FOOTER.split()),
            "unexpected Codex receipt content")
    require(row["created_at"] == row["updated_at"], "edited receipt")


def codex(s, comments, reactions):
    summary, others = summary_rows(comments, CODEX, "<!-- codex-pull-request-review-summary -->")
    codex_state(s, summary["body"])
    receipt = one(others, "Codex receipt")
    codex_receipt(s, receipt)
    plus = one([r for r in reactions if r["user"]["login"] == CODEX and r["content"] == "+1"], "reaction")
    # GitHub's reaction endpoint returns User even for this authenticated bot.
    require(plus["user"]["type"] in {"Bot", "User"} and plus["user"]["id"] == summary["user"]["id"]
            and type(plus["id"]) is int and plus["id"] > 0, "reaction identity")
    delta = (timestamp(plus, "created_at") - timestamp(summary)).total_seconds()
    require(0 <= delta <= 90 and 0 <= (timestamp(summary) - timestamp(receipt)).total_seconds() <= 90, "stale receipt")
    return {"summary": summary["id"], "receipt": receipt["id"], "reaction": plus["id"], "scope": "code"}


def verified(s, comments, reactions, checks):
    return {RABBIT: rabbit(s, comments, checks), CODEX: codex(s, comments, reactions)}
