"""Read only committed dependency data. Never execute or check out a PR tree."""

import json
import os
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

import publish_governance as pub
from osv_audit import scan_online, verify
from osv_inventory import Target, declared_locks, read_lock
from stack_evidence import binding, chain, required


def audit(project, pull, folder):
    head = pull["head"]["sha"]
    base = pull["base"]["sha"]
    repo = folder / "objects"
    subprocess.run(["git", "init", "--bare", "--quiet", "--template=", str(repo)], check=True)
    git = ["git", "-C", str(repo)]
    url = "https://github.com/" + project["full_name"] + ".git"
    subprocess.run(git + ["fetch", "--quiet", "--no-tags", url, head, base],
                   check=True, timeout=120)
    subprocess.run(git + ["merge-base", "--is-ancestor", base, head], check=True)
    locks = tuple(read_lock(repo, head, name) for name in declared_locks(repo, head))
    candidate = Target(head, head, locks)
    evidence = folder / "evidence"
    scan_online(candidate, evidence)
    verify(candidate, evidence)
    receipt = json.loads((evidence / "receipt.json").read_text())
    return min(int(datetime.fromisoformat(row["updated_at"]).timestamp()) + 86400
               for row in receipt["advisory"].values())


def collect(project, proofs):
    if project["private"]:
        return  # Never disclose private package inventories to public registries.
    repo = "repos/" + project["full_name"]
    pulls = pub.pages(repo + "/pulls?state=open")
    for pull in pulls:
        if not required(project, pull, pulls):
            continue
        try:
            list(chain(project, pull, pulls))
            key = binding(project, pull)
            with tempfile.TemporaryDirectory() as temp:
                expiry = audit(project, pull, Path(temp))
            if binding(project, pub.api(f"{repo}/pulls/{pull['number']}")) == key:
                proofs[key] = expiry
        except pub.ERRORS:
            continue  # A missing result always fails publication for this layer.


def main():
    pilot, _, profiles = pub.contract()
    projects = pub.inventory()
    if pilot not in profiles or projects[pilot]["private"] is not True:
        raise ValueError("Missing private pilot")
    proofs = {}
    for key, project in projects.items():
        if os.environ.get("ROLLOUT") != "enabled" and key != pilot:
            continue
        if key in profiles or "*" in profiles:
            try:
                collect(project, proofs)
            except pub.ERRORS:
                continue
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        print("verified=" + json.dumps(proofs, separators=(",", ":")), file=out)


if __name__ == "__main__":
    main()
