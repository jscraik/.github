"""Read only committed dependency data. Never execute or check out a PR tree."""

import json
import os
import re
import signal
import subprocess
import sys
import time
from contextlib import suppress
import tempfile
from datetime import datetime
from pathlib import Path

import publish_governance as pub
from osv_audit import scan_online, verify
from osv_inventory import Target, declared_locks, git, read_lock
from stack_evidence import binding, chain, prior_expiry, protected_default, required


# Leave five minutes of the workflow timeout for teardown and publication.
JOB_SECONDS = 1500
REPO_SECONDS = 360
CANDIDATE_SECONDS = 150
MAX_PULLS = 100
MAX_CANDIDATES = 6
MAX_LOCKS = 16
MAX_BYTES = 8 * 1024 * 1024
MAX_PACKAGES = 5000


class BudgetExpired(Exception):
    """Stop this repository even inside a per-PR exception handler."""


def expired(signum, frame):
    raise BudgetExpired


def limited_locks(repo, head):
    def size(name):
        return int(git(repo, "cat-file", "-s", f"{head}:{name}"))

    if size(".osv-audit.json") > 65536:
        raise ValueError("Oversized audit declaration")
    names = declared_locks(repo, head)
    if len(names) > MAX_LOCKS or sum(size(name) for name in names) > MAX_BYTES:
        raise ValueError("Oversized lock inventory")
    locks = tuple(read_lock(repo, head, name) for name in names)
    if sum(len(lock.packages) + len(lock.local) for lock in locks) > MAX_PACKAGES:
        raise ValueError("Package budget exceeded")
    return locks


def bounded_run(args, env, timeout, **output):
    """Stop helpers as well as the leader on timeout or a supervisor alarm."""
    process = subprocess.Popen(args, start_new_session=True, env=env, **output)
    try:
        status = process.wait(timeout=timeout)
    except BaseException:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        raise
    if status:
        raise ValueError("Candidate audit failed")


def fetch_private(name, head, base, folder, env):
    """Fetch only validated GitHub revisions before starting the offline scanner."""
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", name) or name.split("/")[1] in (".", ".."):
        raise ValueError("Invalid repository")
    if not all(re.fullmatch("[a-f0-9]{40}", sha) for sha in (head, base)):
        raise ValueError("Invalid revision")
    repo = str(folder / "objects")
    quiet = dict(check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["git", "init", "--bare", "--template=", repo], env=env, timeout=10, **quiet)
    args = ["git", "-C", repo, "-c", "http.followRedirects=false",
            "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
            "fetch", "--no-tags", "--no-recurse-submodules",
            f"https://github.com/{name}.git", head, base]
    bounded_run(args, dict(env, GH_TOKEN=os.environ["GH_TOKEN"]), 90,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def audit(project, pull, folder):
    # A separate session lets the supervisor stop Git, registry threads and
    # scanner descendants together. Only the supervisor holds the App token.
    args = [sys.executable, "-B", str(Path(__file__).resolve()), "--candidate",
            project["full_name"], pull["head"]["sha"], pull["base"]["sha"], str(folder)]
    env = dict(PATH=os.environ["PATH"], HOME=str(folder), TMPDIR=str(folder),
               GIT_TERMINAL_PROMPT="0")
    deadline = time.monotonic() + CANDIDATE_SECONDS
    output = {}
    if project["private"]:
        fetch_private(project["full_name"], pull["head"]["sha"], pull["base"]["sha"], folder, env)
        args.append("--prefetched")
        output = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    bounded_run(args, env, deadline - time.monotonic(), **output)
    return int((folder / "expiry").read_text())


def scan(name, head, base, folder, prefetched=False):
    repo = folder / "objects"
    git = ["git", "-C", str(repo)]
    if not prefetched:
        subprocess.run(["git", "init", "--bare", "--quiet", "--template=", str(repo)], check=True)
        url = "https://github.com/" + name + ".git"
        subprocess.run(git + ["fetch", "--quiet", "--no-tags", url, head, base],
                       check=True, timeout=120)
    subprocess.run(git + ["merge-base", "--is-ancestor", base, head], check=True)
    locks = limited_locks(repo, head)
    candidate = Target(head, head, locks)
    evidence = folder / "evidence"
    scan_online(candidate, evidence)
    verify(candidate, evidence)
    receipt = json.loads((evidence / "receipt.json").read_text())
    return min(int(datetime.fromisoformat(row["updated_at"]).timestamp()) + 86400
               for row in receipt["advisory"].values())


def rotated(rows):
    """Advance one starting slot each run even when every audit fails."""
    if not rows:
        return []
    start = (int(os.environ.get("GITHUB_RUN_NUMBER", "1")) - 1) % len(rows)
    return rows[start:] + rows[:start]


def collect(project, proofs, app):
    repo = "repos/" + project["full_name"]
    pulls = pub.pages(repo + "/pulls?state=open", limit=MAX_PULLS)
    protected = protected_default(project, repo, pulls, pub.pages, pub.api)
    eligible = []
    for pull in sorted(pulls, key=lambda p: p["number"]):
        try:
            stacked = required(project, pull, pulls)
            if project["private"] and stacked:
                continue
            if protected or stacked:
                list(chain(project, pull, pulls))
                eligible.append(pull)
        except pub.ERRORS:
            continue
    pending = []
    for pull in rotated(eligible):
        try:
            head = pull["head"]["sha"]
            key = binding(project, pull)
            runs = pub.pages(f"{repo}/commits/{head}/check-runs?filter=latest", "check_runs")
            expiry = prior_expiry(runs, head, key, app)
            if expiry is None:
                pending.append(pull)
            else:
                proofs[key] = expiry
        except pub.ERRORS:
            pending.append(pull)
    for pull in pending[:MAX_CANDIDATES]:
        try:
            key = binding(project, pull)
            with tempfile.TemporaryDirectory() as temp:
                expiry = audit(project, pull, Path(temp))
            if binding(project, pub.api(f"{repo}/pulls/{pull['number']}")) == key:
                proofs[key] = expiry
        except pub.ERRORS:
            continue


def run(proofs, deadline):
    pilot, app, profiles = pub.contract()
    projects = pub.inventory()
    if pilot not in profiles or projects[pilot]["private"] is not True:
        raise ValueError("Missing private pilot")
    for key, project in rotated(sorted(projects.items())):
        if os.environ.get("ROLLOUT") != "enabled" and key != pilot:
            continue
        if key not in profiles and "*" not in profiles:
            continue
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        signal.setitimer(signal.ITIMER_REAL, min(REPO_SECONDS, remaining))
        try:
            collect(project, proofs, app)
        except (BudgetExpired, *pub.ERRORS):
            print("Repository audit incomplete", file=sys.stderr)


def main():
    proofs = {}
    previous = signal.signal(signal.SIGALRM, expired)
    try:
        deadline = time.monotonic() + JOB_SECONDS
        signal.setitimer(signal.ITIMER_REAL, JOB_SECONDS)
        run(proofs, deadline)
    except BudgetExpired:
        print("Audit budget exhausted", file=sys.stderr)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        print("verified=" + json.dumps(proofs, separators=(",", ":")), file=out)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--candidate"]:
        name, head, base, location = sys.argv[2:6]
        folder = Path(location)
        expiry = scan(name, head, base, folder, sys.argv[6:] == ["--prefetched"])
        (folder / "expiry").write_text(str(expiry))
    else:
        main()
