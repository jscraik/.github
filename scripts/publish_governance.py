"""Publish two fail-closed checks from GitHub metadata. Never check out a target."""

import hashlib
import json
import os
import subprocess
import sys

from governance import CHECKS
from sync_labels import OWNER, eligible

RABBIT = "coderabbitai[bot]"
CODEX = "chatgpt-codex-connector[bot]"
ERRORS = (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError, IndexError, AttributeError)


def api(path, payload=None, method="POST"):
    args = ["gh", "api", "--hostname", "github.com", path]
    if payload is not None:
        args.extend(["--method", method, "--input", "-"])
    result = subprocess.run(args, input=json.dumps(payload) if payload is not None else None,
                            capture_output=True, text=True, check=True, timeout=45)
    return json.loads(result.stdout)


def pages(path, key=None):
    result = []
    sep = "&" if "?" in path else "?"
    for number in range(1, 101):
        data = api(f"{path}{sep}per_page=100&page={number}")
        rows = data[key] if key else data
        if not isinstance(rows, list):
            raise ValueError("Invalid page")
        result.extend(rows)
        if len(rows) < 100:
            if key and len(result) != data["total_count"]:
                raise ValueError("Partial results")
            return result
    raise ValueError("Too many pages")


def inventory():
    repos = pages("installation/repositories", "repositories")
    active = {str(r["id"]): r for r in repos if eligible(r)}
    if len({r["id"] for r in repos}) != len(repos):
        raise ValueError("Repeated repository")
    if len(active) < 23 or sum(r["private"] is True for r in active.values()) < 9:
        raise ValueError("Incomplete installation")
    return active


def contract():
    pilot = os.environ["PILOT_ID"]
    app = int(os.environ["APP_ID"])
    profiles = json.loads(os.environ["CI_PROFILES"])
    if app < 1 or not pilot.isdecimal() or not isinstance(profiles, dict):
        raise ValueError("Invalid configuration")
    for bindings in profiles.values():
        validate(bindings, app)
    return pilot, app, profiles


def validate(bindings, app):
    if not isinstance(bindings, dict) or not bindings:
        raise ValueError("No CI sources")
    for name, source in bindings.items():
        if not name.strip() or name in CHECKS or type(source) is not int or source < 1 or source == app:
            raise ValueError("Invalid check binding")


def marker(text, prefix):
    found = [line for line in text.splitlines() if line.startswith(prefix) and line.endswith(" -->")]
    return json.loads(found[0][len(prefix):-4]) if len(found) == 1 else {}


def codex_clean(text, head):
    if not text.startswith("<!-- codex-pull-request-review-summary -->"):
        return False
    state = marker(text, "<!-- codex-review-state:v1 ").get("code_review", {})
    return (state.get("commit_sha") == head and state.get("status") == "completed"
            and state.get("has_any_findings") is False and state.get("has_unresolved_findings") is False)


def rabbit_clean(text, head):
    if not text.startswith("<!-- coderabbit-ai-generated:v1 -->"):
        return False
    state = marker(text, "<!-- final_review_risk_coverage:")
    return (state.get("sourceCommitId") == state.get("coveredCommitId") == head
            and state.get("kind") == "reviewed"
            and "No actionable comments were generated in the recent review." in text.splitlines()
            and "review in progress by coderabbit.ai" not in text)


def clean_comments(comments, head):
    summaries = {}
    for row in comments:
        user, text = row["user"], row["body"]
        if user["type"] != "Bot":
            continue
        if user["login"] == CODEX and text.startswith("<!-- codex-pull-request-review-summary -->"):
            summaries.setdefault(CODEX, []).append(codex_clean(text, head))
        if user["login"] == RABBIT and "<!-- final_review_risk_coverage:" in text:
            summaries.setdefault(RABBIT, []).append(rabbit_clean(text, head))
    return summaries == {CODEX: [True], RABBIT: [True]}


def successful(runs, name, app, head):
    matches = [r for r in runs if r["name"] == name and r["app"]["id"] == app]
    return (len(matches) == 1 and matches[0]["head_sha"] == head
            and matches[0]["status"] == "completed" and matches[0]["conclusion"] == "success")


def reviewed(repo, number, head, runs):
    rabbit = [r for r in runs if r["name"] == "CodeRabbit" and r["app"]["slug"] == "coderabbitai"
              and r["app"]["id"] == 347564]
    if len(rabbit) != 1 or not successful(rabbit, "CodeRabbit", rabbit[0]["app"]["id"], head):
        return False
    comments = pages(f"{repo}/issues/{number}/comments")
    reviews = pages(f"{repo}/pulls/{number}/reviews")
    return clean_comments(comments, head) and not any(
        r["state"] == "CHANGES_REQUESTED" for r in reviews if r["commit_id"] == head)


def publish(repo, head, name, ok, app, runs, identity):
    own = [r for r in runs if r["name"] == name and r["app"]["id"] == app]
    if len(own) > 1 or (own and own[0]["head_sha"] != head):
        raise ValueError("Ambiguous check")
    conclusion = "success" if ok else "failure"
    if own and own[0].get("external_id") == identity and own[0]["status"] == "completed" and own[0]["conclusion"] == conclusion:
        return
    payload = {"external_id": identity, "name": name, "status": "completed", "conclusion": conclusion,
               "output": {"title": name, "summary": "Verified" if ok else "Missing or failed evidence"}}
    path = f"{repo}/check-runs"
    result = (api(f"{path}/{own[0]['id']}", payload, "PATCH") if own
              else api(path, dict(payload, head_sha=head)))
    if result["name"] != name or result["app"]["id"] != app or result["head_sha"] != head:
        raise ValueError("Unexpected check publisher")
    if result["external_id"] != identity or result["status"] != "completed" or result["conclusion"] != conclusion:
        raise ValueError("Unexpected check result")


def identity_for(project, pull, app, bindings):
    values = [project["id"], pull["number"], pull["base"]["ref"], pull["base"]["sha"],
              pull["head"]["sha"], app, bindings]
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def evaluate(repo, pull, bindings, app, identity, trusted):
    head, number = pull["head"]["sha"], pull["number"]
    runs = pages(f"{repo}/commits/{head}/check-runs?filter=latest", "check_runs")
    ci = trusted and all(successful(runs, key, source, head) for key, source in bindings.items())
    try:
        review = trusted and reviewed(repo, number, head, runs)
    except ERRORS:
        review = False
    live = api(f"{repo}/pulls/{number}")
    if live["draft"] or live["base"]["ref"] != pull["base"]["ref"]:
        raise ValueError("PR retargeted")
    if live["state"] != "open" or live["head"]["sha"] != head or live["base"]["sha"] != pull["base"]["sha"]:
        raise ValueError("PR changed")
    publish(repo, head, CHECKS[0], ci, app, runs, identity)
    publish(repo, head, CHECKS[1], review, app, runs, identity)
    return ci and review


def confirmed(repo, head, app, identity):
    runs = pages(f"{repo}/commits/{head}/check-runs?filter=latest", "check_runs")
    own = [r for r in runs if r.get("external_id") == identity]
    return all(successful(own, name, app, head) for name in CHECKS)


def inspect_project(project, bindings, app):
    repo = f"repos/{OWNER}/{project['name']}"
    pulls = [p for p in pages(f"{repo}/pulls?state=open")
             if p["base"]["ref"] == project["default_branch"] and not p["draft"]]
    heads = [p["head"]["sha"] for p in pulls]
    for pull in pulls:
        head = pull["head"]["sha"]
        trusted = heads.count(head) == 1 and (pull["head"]["repo"] or {}).get("id") == project["id"]
        identity = identity_for(project, pull, app, bindings)
        try:
            ok = evaluate(repo, pull, bindings, app, identity, trusted)
            if ok and not confirmed(repo, head, app, identity):
                raise ValueError("Check readback failed")
            yield identity if ok else None
        except ERRORS:
            yield False


def bindings_for(profiles, key):
    if key in profiles:
        return profiles[key]
    return profiles["*"]


def main():
    pilot, app, profiles = contract()
    projects = inventory()
    if projects[pilot]["private"] is not True:
        raise ValueError("Pilot must be private")
    targets = projects if os.environ.get("ROLLOUT") == "enabled" else {pilot: projects[pilot]}
    results, errors = [], 0
    for key, project in targets.items():
        try:
            results.extend(inspect_project(project, bindings_for(profiles, key), app))
        except ERRORS:
            errors += 1
    errors += sum(r is False for r in results)
    proofs = [r for r in results if r]
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print("proofs=" + json.dumps(proofs), file=output)
    print(json.dumps(dict(projects=len(targets), errors=errors, verified=len(proofs), prs=len(results))))
    return int(bool(errors))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ERRORS:
        sys.exit("Check installation, inventory and publisher configuration")
