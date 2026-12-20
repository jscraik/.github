"""Read a reviewed, owner-signed evidence commitment. Always report shadow results."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pr_evidence as shared
from verify_pr import FIELD, sections

OWNER = "jscraik"
PREFIX = "Evidence-v1: "
MEDIA = {"visual", "demo", "walkthrough"}


def require(condition):
    if not condition:
        raise ValueError("refresh proof")


def repository(repo):
    return json.loads(subprocess.check_output(
        ["gh", "api", "repos/" + repo], stderr=subprocess.PIPE, timeout=30))


def collect(repo, number):
    info = repository(repo)
    require(info["full_name"] == repo and info["owner"]["login"] == OWNER)
    path = f"pulls/{number}"
    pr = shared.api(repo, path)
    require(pr["state"] == "open" and pr["number"] == number)
    fields = FIELD.findall(sections(pr["body"])["Evidence"])
    values = {}
    for key in ("PR structure", "Evidence categories", "PR artifacts"):
        values[key], = [v for k, v in fields if k == key]
    categories = [tag.strip() for tag in values["Evidence categories"].split(",")]
    stack = shared.native_stack(repo, number)
    rows = shared.api(repo, path + "/artifacts?commit_oid=current", True)
    artifacts = []
    items = {}
    for row in rows:
        if not row["name"].startswith("pr-evidence-"):
            continue
        item = shared.parse_artifact(repo, number, row)
        require(row["commit_oid"] == pr["head"]["sha"])
        require(row["creator"]["login"] == item["publisher"])
        require(str(row["id"]) not in items)
        artifacts.append(item)
        items[str(row["id"])] = dict(digest=shared.digest(item), publisher=item["publisher"],
                                     updated=row["updated_at"], reports=sorted(item["reports"]))
    subject = dict(repository=repo, repository_id=info["id"], pr_number=number,
                head_sha=pr["head"]["sha"], comparison_base_sha=pr["base"]["sha"],
                refs=[pr[k]["ref"] for k in ("head", "base")],
                body=hashlib.sha256(pr["body"].encode()).hexdigest(),
                version=shared.POLICY["version"], policy=hashlib.sha256(shared.RAW).hexdigest(),
                validator=hashlib.sha256(Path(shared.__file__).read_bytes()).hexdigest(),
                structure=values["PR structure"].partition(" ")[0], categories=categories,
                stack=stack, artifacts=items, author=pr["user"]["login"])
    return subject, artifacts, values["PR structure"].partition(" ")[2]


def snapshot(repo, number):
    return collect(repo, number)[0]


def signed_review(repo, number):
    # Trust GitHub's verified SSH committer identity, never PR-provided content.
    ref = f"heads/codex/evidence-{number}"
    sha = shared.api(repo, "git/ref/" + ref)["object"]["sha"]
    require(shared.SHA.fullmatch(sha))
    row = shared.api(repo, "commits/" + sha)
    commit = row["commit"]
    check = commit["verification"]
    require(row["sha"] == sha and row["committer"]["login"] == OWNER)
    require(check["verified"] is True and check["reason"] == "valid")
    require(check["signature"].startswith("-----BEGIN SSH SIGNATURE-----"))
    line, = [s for s in commit["message"].splitlines() if s.startswith(PREFIX)]
    return sha, json.loads(line[len(PREFIX):])


def sole_owner(subject):
    repo = subject["repository"]
    info = repository(repo)
    require(info["id"] == subject["repository_id"] and info["private"] is True)
    require(info["owner"]["type"] == "User" and info["owner"]["login"] == OWNER)
    require(subject["author"] == OWNER)
    members = shared.api(repo, "collaborators?affiliation=all&per_page=2")
    require([m["login"] for m in members] == [OWNER])


def readback(subject, kind, key, media):
    """Only retrieve signed GitHub asset IDs after matching the reviewed artifact."""
    repo, number = subject["repository"], subject["pr_number"]
    rows = shared.api(repo, f"pulls/{number}/artifacts?commit_oid=current", True)
    row, = [r for r in rows if str(r["id"]) == key]
    item = shared.parse_artifact(repo, number, row)
    require(shared.digest(item) == subject["artifacts"][key]["digest"])
    field = "screenshots" if kind == "visual" else "video"
    prefix = "https://github.com/user-attachments/assets/"
    linked = re.findall(re.escape(prefix) + r"([\w-]+)", item["reports"][kind][field])
    ids = media["asset_ids"]
    require(ids == linked and 0 < len(ids) <= 12 and len(set(ids)) == len(ids))
    observed = []
    for asset, expected in zip(ids, media["attachment_sha256"], strict=True):
        require(re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", asset))
        result = subprocess.run(["gh", "api", "--hostname", "github.com", prefix + asset,
                                 "-H", "Accept: application/octet-stream"],
                                check=True, capture_output=True, timeout=60)
        require(result.stdout)
        observed.append(hashlib.sha256(result.stdout).hexdigest())
        require(observed[-1] == expected)
    return observed


def binding(subject, review):
    require(review["subject"] == shared.digest(subject))
    require(review["classification_reviewed"] is True)
    stamp = datetime.fromisoformat(review["checked_at"])
    require(timedelta() <= datetime.now(timezone.utc) - stamp < timedelta(hours=24))
    proof = {k: subject[k] for k in ("repository", "pr_number", "head_sha",
             "comparison_base_sha", "version", "structure", "categories", "stack")}
    proof.update(classification_reviewed=True, media={}, verified={})
    for key, item in subject["artifacts"].items():
        proof["verified"][key] = dict(publisher=item["publisher"], digest=item["digest"],
                                      stack=subject["stack"], categories=subject["categories"],
                                      attachments={})
    kinds = MEDIA.intersection(shared.reports_for(subject))
    require(set(review["media"]) == kinds)
    solo = review["audience"] == "sole_owner"
    if solo:
        require(kinds == {"demo"} and "interactive_feature" in subject["categories"])
        sole_owner(subject)
    else:
        require(review["audience"] == ("reviewer" if kinds else "none"))
    for kind in kinds:
        media = review["media"][kind]
        key = media["artifact"]
        item = subject["artifacts"][key]
        require(kind in item["reports"] and media["consent"] is True)
        require(media["playback"] is True and media["privacy"] is True)
        if solo:
            require(item["publisher"] == OWNER and media["actor"] == OWNER)
            require(media["independent_reviewer_verified"] is False)
            require(type(media["frames"]) is int and media["frames"] > 1)
            require(len(media["attachment_sha256"]) == 1)
        else:
            require(media["independent_reviewer_verified"] is True)
            require(re.fullmatch("[a-zA-Z0-9-]{1,39}", media["actor"]))
            require(media["actor"].lower() not in {subject["author"].lower(), item["publisher"].lower()})
        require(media["audience"] is True)
        proof["media"][kind] = media
        proof["verified"][key]["attachments"][kind] = readback(subject, kind, key, media)
    require(timedelta() <= datetime.now(timezone.utc) - stamp < timedelta(hours=24))
    return proof


def evaluate(repo, number, expected_head):
    before, artifacts, reason = collect(repo, number)
    require(before["head_sha"] == expected_head)
    receipt = signed_review(repo, number)
    proof = binding(before, receipt[1])
    # Validate the same current-head rows that were bound into the signed subject.
    after = snapshot(repo, number)
    require(after == before and signed_review(repo, number) == receipt)
    outcome, action = shared.decide(dict(
        proof, operation="evidence", provider="verified", reason=reason, artifacts=artifacts,
        final_head=after["head_sha"], final_base=after["comparison_base_sha"]))
    require(binding(before, receipt[1]) == proof)
    if outcome == "accepted" and receipt[1]["audience"] == "sole_owner":
        action = "owner_decode_verified"
    return outcome, action


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("repository")
    parser.add_argument("number", type=int)
    parser.add_argument("head")
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    try:
        require(re.fullmatch(OWNER + r"/[A-Za-z0-9_.-]+", args.repository))
        require(args.number > 0 and shared.SHA.fullmatch(args.head))
        if args.prepare:
            subject = snapshot(args.repository, args.number)
            require(subject["head_sha"] == args.head)
            print(json.dumps(dict(subject=shared.digest(subject), categories=subject["categories"],
                                  artifacts=subject["artifacts"], classification_reviewed=False)))
            return 0
        outcome, action = evaluate(args.repository, args.number, args.head)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError,
            IndexError, AttributeError, OverflowError):
        outcome, action = "pending", "refresh_signed_proof"
    print(json.dumps(dict(outcome=outcome, action=action, advisory=True, merge_authorized=False)))
    return int(outcome not in ("accepted", "not_applicable"))


if __name__ == "__main__":
    sys.exit(main())
