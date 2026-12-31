"""Read only committed dependency data. Never execute or check out a PR tree."""

import json
import os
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


def audit(project, pull, folder):
    # A separate session lets the supervisor stop Git, registry threads and
    # scanner descendants together. Only the supervisor holds the App token.
    args = [sys.executable, "-B", str(Path(__file__).resolve()), "--candidate",
            project["full_name"], pull["head"]["sha"], pull["base"]["sha"], str(folder)]
    env = dict(PATH=os.environ["PATH"], HOME=str(folder), TMPDIR=str(folder),
               GIT_TERMINAL_PROMPT="0")
    process = subprocess.Popen(args, start_new_session=True, env=env)
    try:
        if process.wait(timeout=CANDIDATE_SECONDS):
            raise ValueError("Candidate audit failed")
    finally:
        if process.poll() is None:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()
    return int((folder / "expiry").read_text())


def scan(name, head, base, folder):
    repo = folder / "objects"
    subprocess.run(["git", "init", "--bare", "--quiet", "--template=", str(repo)], check=True)
    git = ["git", "-C", str(repo)]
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
    if project["private"]:
        return
    repo = "repos/" + project["full_name"]
    pulls = pub.pages(repo + "/pulls?state=open", limit=MAX_PULLS)
    protected = protected_default(project, repo, pulls, pub.pages, pub.api)
    eligible = []
    for pull in sorted(pulls, key=lambda p: p["number"]):
        try:
            if protected or required(project, pull, pulls):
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
        name, head, base, location = sys.argv[2:]
        folder = Path(location)
        expiry = scan(name, head, base, folder)
        (folder / "expiry").write_text(str(expiry))
    else:
        main()
