"""Dispatch-only SDK pilot publisher. No pull request or branch writes."""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "sdk_policy"))
import hosted_readiness as gate
import readiness_pilot as live

NUMBER = 243
MERGE = "f0f29b96eb9d51de21f0a4b90de0f9010606629a"


def dispatch(env):
    required = {"GITHUB_REPOSITORY": "jscraik/.github", "GITHUB_REF": "refs/heads/main",
                "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_RUN_ATTEMPT": "1",
                "GITHUB_ACTOR": "jscraik", "GITHUB_TRIGGERING_ACTOR": "jscraik", "APP_ID": str(gate.APP)}
    gate.require(all(env.get(k) == v for k, v in required.items()), "untrusted dispatch")
    number = int(env["PR"])
    gate.require(number == NUMBER and env["GITHUB_RUN_ID"].isdigit(), "dispatch identity")
    return number, env["GRANT"], env["GITHUB_RUN_ID"]


def write(method, suffix, payload):
    endpoint = f"repos/{gate.REPO}/check-runs" + suffix
    result = subprocess.run(["gh", "api", "--hostname", "github.com", "--method", method, endpoint, "--input", "-"],
                            input=json.dumps(payload).encode(), capture_output=True, check=True, timeout=45)
    row = json.loads(result.stdout)
    gate.require(row["app"]["id"] == gate.APP and row["name"] == gate.CHECK, "wrong check producer")
    return row


def complete(check, result, proof):
    payload = {"status": "completed", "conclusion": result, "external_id": gate.digest(proof),
               "output": {"title": "SDK readiness " + result, "summary": json.dumps(proof, sort_keys=True)}}
    row = write("PATCH", "/" + str(check["id"]), payload)
    gate.require(row["head_sha"] == check["head_sha"] and row["conclusion"] == result, "publication mismatch")


def only_check(s, check):
    rows = live.runs(s["merge"])
    gate.require(not live.runs(s["head"]) and len(rows) == 1, "conflicting checks")
    gate.require(rows[0]["id"] == check["id"] and rows[0]["app"]["id"] == gate.APP, "check identity")


def retryable(row):
    if row["status"] == "completed":
        return row["conclusion"] == "failure"
    if row["status"] != "in_progress" or row["conclusion"] is not None:
        return False
    # The serialized workflow times out after ten minutes. Allow clock skew.
    started = datetime.strptime(row["started_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - started >= timedelta(minutes=15)


def publish(number, grant, run):
    gate.require(number == NUMBER, "outside pilot")
    s = live.current(number)
    gate.require(s["merge"] == MERGE and grant == gate.authorization(s), "authorization")
    rule = live.ruleset(audited_revision=os.environ.get("AUDIT_REVISION", ""))
    proof = live.evidence(s, grant, run)
    gate.require(not live.runs(s["head"]), "existing readiness")
    rows = live.runs(MERGE)
    if rows:
        gate.require(len(rows) == 1, "conflicting checks")
        check = rows[0]
        gate.require(check["name"] == gate.CHECK and check["app"]["id"] == gate.APP
                     and check["head_sha"] == MERGE and retryable(check), "not a retryable check")
    else:
        check = write("POST", "", {"name": gate.CHECK, "head_sha": MERGE, "status": "in_progress"})
    finish(s, grant, run, rule, proof, check)


def finish(s, grant, run, rule, proof, check):
    try:
        gate.require(check["head_sha"] == s["merge"], "target")
        gate.require(live.evidence(s, grant, run) == proof, "evidence changed")
        only_check(s, check)
        gate.require(live.current(NUMBER) == s, "revision changed")
        gate.require(live.ruleset(audited_revision=os.environ.get("AUDIT_REVISION", "")) == rule, "rule changed")
    except Exception:
        complete(check, "failure", {"subject": s, "result": "blocked", "run": run})
        raise
    complete(check, "success", proof)


def revalidate(row):
    try:
        s = live.current(NUMBER)
        gate.require(s["merge"] == MERGE, "test merge changed")
        only_check(s, row)
        proof = json.loads(row["output"]["summary"])
        gate.require(row["external_id"] == gate.digest(proof), "digest")
        live.ruleset(audited_revision=os.environ.get("AUDIT_REVISION", ""))
        expected = live.evidence(s, gate.authorization(s), proof["run"])
        gate.require(expected == proof and live.current(s["pr"]) == s, "stale")
    except Exception:
        complete(row, "failure", {"pr": NUMBER, "result": "revoked"})
        raise


def reconcile():
    for row in live.check_runs(MERGE):
        if row["app"]["id"] == gate.APP and row["head_sha"] == MERGE and row["conclusion"] == "success":
            revalidate(row)


def main():
    if not os.environ.get("AUDIT_REVISION") or os.environ["GITHUB_EVENT_NAME"] == "schedule":
        reconcile()
        gate.require(bool(os.environ.get("AUDIT_REVISION")), "ruleset audit unavailable")
    else:
        publish(*dispatch(os.environ))


if __name__ == "__main__":
    main()
