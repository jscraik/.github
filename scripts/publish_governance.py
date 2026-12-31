"""Publish fail-closed checks from GitHub metadata. Never check out a target."""

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta

import classify_pr
import stack_evidence
from governance import CHECKS
from sync_labels import COMPANY, eligible, enrollment, require_coverage, target_owner

RABBIT = "coderabbitai[bot]"
CODEX = "chatgpt-codex-connector[bot]"
CIRCLECI = "circleci-app[bot]"
CIRCLECI_ID = 127350680
ERRORS = (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError, IndexError, AttributeError)


def api(path, payload=None, method="POST"):
    args = ["gh", "api", "--hostname", "github.com", path]
    if payload is not None:
        args.extend(["--method", method, "--input", "-"])
    result = subprocess.run(args, input=json.dumps(payload) if payload is not None else None,
                            capture_output=True, text=True, check=True, timeout=45)
    return json.loads(result.stdout)


def pages(path, key=None, *, limit=None):
    result = []
    sep = "&" if "?" in path else "?"
    for number in range(1, 101):
        data = api(f"{path}{sep}per_page=100&page={number}")
        rows = data[key] if key else data
        if not isinstance(rows, list):
            raise ValueError("Invalid page")
        result.extend(rows)
        if limit is not None and len(result) > limit:
            raise ValueError('Inventory exceeds audit budget')
        if len(rows) < 100:
            if key and len(result) != data["total_count"]:
                raise ValueError("Partial results")
            return result
    raise ValueError("Too many pages")


def inventory():
    repos = pages("installation/repositories", "repositories")
    if target_owner() == COMPANY:
        print("Publisher covers installation-visible repositories. Verify against admin inventory.")
    active = {str(r["id"]): r for r in repos if eligible(r)}
    if len({r["id"] for r in repos}) != len(repos):
        raise ValueError("Repeated repository")
    require_coverage(active, sum(r["private"] is True for r in active.values()))
    return active


def contract():
    pilot = os.environ["PILOT_ID"]
    app = int(os.environ["APP_ID"])
    profiles = json.loads(os.environ["CI_PROFILES"])
    if app < 1 or not pilot.isdecimal() or not isinstance(profiles, dict):
        raise ValueError("Invalid configuration")
    ids = enrollment()
    if ids is not None and (pilot not in ids or not profiles.keys() <= ids):
        raise ValueError("Invalid enrollment configuration")
    for bindings in profiles.values():
        validate(bindings, app)
    return pilot, app, profiles


def needs_status_token():
    _, _, profiles = contract()
    return any(CIRCLECI in bindings.values() for bindings in profiles.values())


def validate(bindings, app):
    if not isinstance(bindings, dict) or not bindings:
        raise ValueError("No CI sources")
    for name, source in bindings.items():
        if source == CIRCLECI and name.startswith("ci/circleci: ") and name.partition(": ")[2].strip():
            continue
        if not name.strip() or name == 'governance/osv' or name in CHECKS or type(source) is not int or source < 1 or source == app:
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


def summary_failure(comments, head):
    for login, name, prefix, validate in (
        (CODEX, "Codex", "<!-- codex-pull-request-review-summary -->", codex_clean),
        (RABBIT, "CodeRabbit", "<!-- final_review_risk_coverage:", rabbit_clean),
    ):
        texts = [row["body"] for row in comments
                 if row["user"]["type"] == "Bot" and row["user"]["login"] == login
                 and (row["body"].startswith(prefix) if login == CODEX else prefix in row["body"])]
        if len(texts) != 1:
            return f"{name} review summary is missing or ambiguous."
        try:
            if not validate(texts[0], head):
                return f"{name} has no completed, clean review for this commit."
        except ERRORS:
            return f"{name} review summary could not be parsed."
    return None


def successful(runs, name, app, head):
    matches = [r for r in runs if r["name"] == name and r["app"]["id"] == app]
    return (len(matches) == 1 and matches[0]["head_sha"] == head
            and matches[0]["status"] == "completed" and matches[0]["conclusion"] == "success")


def circleci_success(repo, head, required):
    # GitHub returns individual commit statuses newest first. A new pending
    # result or a different publisher must supersede an older success.
    token = os.environ.get("STATUS_READ_TOKEN")
    if not token:
        return False
    path = f"{repo}/commits/{head}/statuses?per_page=100"
    response = subprocess.run(
        ["gh", "api", "--hostname", "github.com", "--paginate", "--slurp", path],
        env=dict(os.environ, GH_TOKEN=token), capture_output=True, text=True,
        timeout=45, check=True)
    batches = json.loads(response.stdout)
    if not isinstance(batches, list) or not all(isinstance(batch, list) for batch in batches):
        return False
    latest = {}
    for batch in batches:
        for row in batch:
            latest.setdefault(row["context"].casefold(), row)
    for name in required:
        row = latest.get(name.casefold(), {})
        actor = row.get("creator") or {}
        if (row.get("context") != name or row.get("state") != "success"
                or actor.get("type") != "Bot" or actor.get("login") != CIRCLECI
                or actor.get("id") != CIRCLECI_ID):
            return False
    return True


def ci_success(repo, head, bindings, runs):
    statuses = [name for name, source in bindings.items() if source == CIRCLECI]
    if not all(successful(runs, name, source, head)
               for name, source in bindings.items() if source != CIRCLECI):
        return False
    return bool(bindings) and (not statuses or circleci_success(repo, head, statuses))


def rabbit_failure(runs, comments, head):
    matches = [r for r in runs if r["name"] == "CodeRabbit" and r["app"]["slug"] == "coderabbitai"
               and r["app"]["id"] == 347564]
    if len(matches) != 1 or matches[0]["head_sha"] != head:
        return "CodeRabbit has no unique trusted check for this commit."
    check = matches[0]
    if check["status"] != "completed":
        return "CodeRabbit review is still pending."
    if check["conclusion"] == "neutral":
        summary = (check.get("output") or {}).get("summary") or ""
        if summary.startswith("Result: Rate limited - Review rate limited"):
            if any(quota_notice(row, check) for row in comments):
                return "CodeRabbit review unavailable — included allowance exhausted."
            return "CodeRabbit review unavailable — rate limited."
        return "CodeRabbit returned a neutral check without a successful review."
    if check["conclusion"] != "success":
        return "CodeRabbit did not complete successfully."
    return None


def quota_notice(row, check):
    user, text = row["user"], row["body"]
    if user["type"] != "Bot" or user["login"] != RABBIT:
        return False
    try:
        start = datetime.fromisoformat(check["started_at"])
        end = datetime.fromisoformat(check["completed_at"])
        updated = datetime.fromisoformat(row["updated_at"])
        # The bot can edit its notice just before creating an instantaneous check.
        return (start - timedelta(seconds=5) <= updated <= end
                and text.startswith("<!-- coderabbit-ai-generated:v1 -->")
                and "<!-- This is an auto-generated comment: rate limited by coderabbit.ai -->" in text.splitlines()
                and "> The included review limit has been reached" in text)
    except (KeyError, TypeError, ValueError):
        return False


def review_failure(repo, number, head, runs):
    comments = pages(f"{repo}/issues/{number}/comments")
    reason = rabbit_failure(runs, comments, head)
    if reason:
        return reason
    reason = summary_failure(comments, head)
    if reason:
        return reason
    reviews = pages(f"{repo}/pulls/{number}/reviews")
    if any(r["state"] == "CHANGES_REQUESTED" for r in reviews if r["commit_id"] == head):
        return "A reviewer requested changes on this commit."
    return None


def publish(repo, head, name, ok, app, runs, identity, summary):
    own = [r for r in runs if r["name"] == name and r["app"]["id"] == app]
    if len(own) > 1 or (own and own[0]["head_sha"] != head):
        raise ValueError("Ambiguous check")
    conclusion = "success" if ok else "failure"
    if (own and own[0].get("external_id") == identity and own[0]["status"] == "completed"
            and own[0]["conclusion"] == conclusion and (own[0].get("output") or {}).get("summary") == summary):
        return
    payload = {"external_id": identity, "name": name, "status": "completed", "conclusion": conclusion,
               "output": {"title": name, "summary": summary}}
    path = f"{repo}/check-runs"
    result = (api(f"{path}/{own[0]['id']}", payload, "PATCH") if own
              else api(path, dict(payload, head_sha=head)))
    if result["name"] != name or result["app"]["id"] != app or result["head_sha"] != head:
        raise ValueError("Unexpected check publisher")
    if result["external_id"] != identity or result["status"] != "completed" or result["conclusion"] != conclusion:
        raise ValueError("Unexpected check result")
    if result["output"]["summary"] != summary:
        raise ValueError("Unexpected check summary")


def identity_for(project, pull, app, bindings):
    values = [project["id"], pull["number"], pull["base"]["ref"], pull["base"]["sha"],
              pull["head"]["sha"], pull["title"], app, bindings]
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def label_failure(repo, pull, trusted):
    if not trusted:
        return "The PR head is external or shared by multiple pull requests."
    try:
        return classify_pr.reconcile(repo, pull, api, pages)
    except ERRORS:
        return "Cannot verify PR labels. Check label sync and Issues write access."


def evaluate(repo, pull, bindings, app, identity, trusted, *, stack=None):
    head, number = pull["head"]["sha"], pull["number"]
    runs = pages(f"{repo}/commits/{head}/check-runs?filter=latest", "check_runs")
    reason = "The PR head is external or shared by multiple pull requests."
    try:
        ci = trusted and ci_success(repo, head, bindings, runs)
    except ERRORS:
        ci = False
    ci_reason = "One or more required CI checks lack a trusted success on this commit." if trusted else reason
    try:
        if trusted:
            reason = review_failure(repo, number, head, runs)
    except ERRORS:
        reason = "GitHub review evidence could not be retrieved or validated."
    review = reason is None
    live = api(f"{repo}/pulls/{number}")
    if live["draft"] or live["base"]["ref"] != pull["base"]["ref"]:
        raise ValueError("PR retargeted")
    if live["state"] != "open" or live["head"]["sha"] != head or live["base"]["sha"] != pull["base"]["sha"]:
        raise ValueError("PR changed")
    if stack is not None:
        project, proofs = stack
        current = pages(f"{repo}/pulls?state=open")
        matches = [p for p in current if p["number"] == number]
        proof = None
        if trusted and len(matches) == 1 and stack_evidence.binding(project, matches[0]) == stack_evidence.binding(project, live):
            proof = stack_evidence.proof(project, live, current, proofs)
        publish(repo, head, "governance/osv", bool(proof), app, runs, proof or "invalid",
                "Verified" if proof else "Restack on the live parent and refresh OSV evidence.")
        if not proof:
            ci, ci_reason = False, "Missing current stack OSV evidence."
    publish(repo, head, CHECKS[0], ci, app, runs, identity, "Verified" if ci else ci_reason)
    labels = label_failure(repo, live, trusted) if pull["title"] == live["title"] else "PR title changed."
    publish(repo, head, CHECKS[2], not labels, app, runs, identity, labels or "Verified")
    publish(repo, head, CHECKS[1], review, app, runs, identity, reason or "Verified")
    return ci and review and not labels


def confirmed(repo, head, app, identity):
    runs = pages(f"{repo}/commits/{head}/check-runs?filter=latest", "check_runs")
    own = [r for r in runs if r.get("external_id") == identity]
    return all(successful(own, name, app, head) for name in CHECKS)


def inspect_project(project, bindings, app):
    repo = f"repos/{target_owner()}/{project['name']}"
    pulls = pages(f"{repo}/pulls?state=open")
    protected = stack_evidence.protected_default(project, repo, pulls, pages, api)
    heads = [p["head"]["sha"] for p in pulls]
    proofs = json.loads(os.environ.get("STACK_OSV_PROOFS") or "{}")
    for pull in pulls:
        head = pull["head"]["sha"]
        layered = protected or stack_evidence.required(project, pull, pulls)
        if pull["draft"]:
            if layered:
                if not withdraw(repo, head, app, "Draft requires fresh stack evidence."):
                    yield False
            continue
        trusted = heads.count(head) == 1 and (pull["head"]["repo"] or {}).get("id") == project["id"]
        identity = identity_for(project, pull, app, bindings)
        try:
            options = {"stack": (project, proofs)} if layered else {}
            ok = evaluate(repo, pull, bindings, app, identity, trusted, **options)
            if ok and not confirmed(repo, head, app, identity):
                raise ValueError("Check readback failed")
            yield identity if ok else None
        except ERRORS:
            if layered:
                withdraw(repo, head, app, "Stack verification unavailable.")
            yield False


def withdraw(repo, head, app, reason):
    try:
        invalidate(repo, head, app, reason)
        return True
    except ERRORS:
        print(f"Check withdrawal failed for {head}", file=sys.stderr)
        return False


def revoke_unmapped(project, app):
    """Withdraw a previously published CI pass if its profile disappears."""
    repo = f"repos/{target_owner()}/{project['name']}"
    heads = {pr["head"]["sha"] for pr in pages(f"{repo}/pulls?state=open")}
    failures = [h for h in heads if not withdraw(repo, h, app, "Required CI profile is missing.")]
    if failures:
        raise ValueError("Incomplete check withdrawal")


def invalidate(repo, head, app, reason):
    runs = pages(f"{repo}/commits/{head}/check-runs?filter=latest", "check_runs")
    for name in (CHECKS[0], "governance/osv"):
        if any(r["name"] == name and r["app"]["id"] == app for r in runs):
            publish(repo, head, name, False, app, runs, "unmapped", reason)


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
    if pilot not in profiles:
        revoke_unmapped(projects[pilot], app)
        raise ValueError("Missing pilot profile")
    results, errors, unmapped = [], 0, 0
    for key, project in targets.items():
        try:
            if key not in profiles and "*" not in profiles:
                unmapped += 1
                revoke_unmapped(project, app)
                continue
            results.extend(inspect_project(project, bindings_for(profiles, key), app))
        except ERRORS:
            errors += 1
    errors += sum(r is False for r in results)
    proofs = [r for r in results if r]
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print("proofs=" + json.dumps(proofs), file=output)
    print(json.dumps(dict(projects=len(targets), unmapped=unmapped, errors=errors,
                          verified=len(proofs), prs=len(results))))
    return int(bool(errors))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ERRORS:
        sys.exit("Check installation, inventory and publisher configuration")
