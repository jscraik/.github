"""Read-only PR evidence decisions. Only the caller can establish observation trust."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

RAW = Path(__file__).with_name("pr-evidence.v1.json").read_bytes()
PIN = "c4c93e939932d41a4d636353fe3fc9bd0c3de77db263aa8d0d1c9392af35cc02"
POLICY = json.loads(RAW)
SHA = re.compile("[0-9a-f]{40}")
INVALID = ("blocked", "ARTIFACT_INVALID")
STALE = ("blocked", "ARTIFACT_STALE")
MISSING = ("blocked", "ARTIFACT_REQUIRED")
DENIED = ("blocked", "ARTIFACT_ACCESS_DENIED")
UNKNOWN = ("pending", "ARTIFACT_PUBLICATION_UNKNOWN")


def meaningful(value):
    return isinstance(value, str) and bool(re.search(r"\w", value)) and not re.fullmatch(
        r"todo|tbd|none|pending|n/?a|unknown|placeholder|<.*>", value.strip(), re.I
    )


def preflight(data):
    if hashlib.sha256(RAW).hexdigest() != PIN or data.get("version") != POLICY["version"]:
        return "blocked", "POLICY_VERSION_MISMATCH"
    if data.get("write_access") and data.get("trusted_code") is not True:
        return "blocked", "deny_execution"
    if data.get("unsafe") or data.get("private_frames"):
        return "blocked", "EVIDENCE_UNSAFE"
    state = data.get("provider")
    if state == "access_denied":
        return DENIED
    if state == "unsupported":
        return "blocked", "ARTIFACT_UNSUPPORTED"
    if data.get("unacknowledged"):
        if (state == "verified" and data.get("operation") == "publish"
                and data.get("remote_matches") is True and data.get("approved") is True):
            return "accepted", "reuse_existing"
        return UNKNOWN
    if state != "verified":
        return "blocked", "retry_read"


def lifecycle(data):
    op = data.get("operation")
    if op == "rollback":
        return "pending", "verify_existing_gates"
    if op == "merge":
        if data.get("independent_review") is not True:
            return "blocked", "require_review"
        return "review", "verify_existing_gates"
    if op == "record":
        pref = data.get("preference")
        if pref == "never" or (pref not in ("ask", "always") and data.get("opted_out")):
            return "pending", "suppress_offer_and_capture"
        if data.get("recording_permission") is not True:
            return "blocked", "stop_recording"
        if data.get("format") == "screenshot" and data.get("scope") != "pr_demos":
            pref = "ask"
        return "pending", "draft_only" if pref == "always" else "offer_once"
    if op == "publish":
        if data.get("approved") is not True:
            return "pending", "local_only"
        if data.get("privacy_checked") is not True:
            return "blocked", "EVIDENCE_UNSAFE"
        if data.get("raw_excluded") is True:
            return "accepted", "exclude_raw"
        return "pending", "verify_after_write"


def structure(data):
    kind = data.get("structure")
    action = POLICY["structure"].get(kind, "review")
    if kind == "independent" and not data.get("stack"):
        return "accepted", action
    if kind == "inseparable" and meaningful(data.get("reason")) and not data.get("stack"):
        return "accepted", action
    if kind != "dependent_separable":
        return "review", action
    stack = data.get("stack")
    if not stack:
        return "blocked", "STACK_REQUIRED"
    if stack.get("incomplete"):
        return "pending", "reconcile_then_resume"
    layers = stack["ordered_pr_heads"]
    parents = stack["parent_refs"]
    if (not stack.get("stack_id") or stack.get("ancestry_verified") is not True
            or len(layers) < 2 or len(layers) != len(parents)
            or len({layer["ref"] for layer in layers}) != len(layers)
            or stack["trunk"] in {layer["ref"] for layer in layers}):
        return "blocked", "STACK_UNVERIFIED"
    expected = stack["trunk"]
    base_sha = stack["trunk_sha"]
    seen = set()
    for layer, parent in zip(layers, parents):
        if (parent != expected or layer["number"] in seen or not SHA.fullmatch(base_sha)
                or not SHA.fullmatch(layer["sha"]) or not meaningful(layer["ref"])):
            return "blocked", "STACK_UNVERIFIED"
        seen.add(layer["number"])
        if layer["number"] == data["pr_number"]:
            if layer["sha"] != data["head_sha"] or base_sha != data["comparison_base_sha"]:
                return STALE
        expected, base_sha = layer["ref"], layer["sha"]
    if data["pr_number"] not in seen:
        return "blocked", "STACK_UNVERIFIED"
    return "accepted", action


def reports_for(data):
    categories = data["categories"]
    if not isinstance(categories, list) or not categories:
        raise ValueError
    required = set()
    for category in categories:
        required.update(POLICY["requirements"][category])
    if data.get("stack"):
        top = data["stack"]["ordered_pr_heads"][-1]["number"] == data["pr_number"]
        required.update(POLICY["requirements"]["stack_top" if top else "stack_layer"])
    return required


def check_media(data, kind, proof):
    media = data.get("media", {}).get(kind)
    if not media:
        return "pending", "verify_media"
    hashes = media.get("attachment_sha256")
    if not isinstance(hashes, list) or not hashes or not all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes):
        return INVALID
    if proof["attachments"][kind] != hashes:
        return STALE
    if media.get("revision") != data["head_sha"]:
        return STALE
    if media.get("audience") is False:
        return DENIED
    if media.get("privacy") is False:
        return "blocked", "EVIDENCE_UNSAFE"
    if not all(media.get(k) is True for k in POLICY["capture"]["checks"] if k != "revision"):
        return INVALID
    demo_categories = {category for category in data["categories"]
                       if "demo" in POLICY["requirements"][category]}
    result_only = kind == "demo" and demo_categories == {"interactive_feature"}
    if not result_only and (len(hashes) < 2 or media.get("baseline") != data["comparison_base_sha"]):
        return INVALID


def check_artifact(data, item, required):
    if not isinstance(item.get("commit_oid"), str) or not SHA.fullmatch(item["commit_oid"]):
        return INVALID
    if item["commit_oid"] != data["head_sha"] or item.get("base") != data["comparison_base_sha"]:
        return STALE
    if item["repository"] != data["repository"] or item["pr_number"] != data["pr_number"]:
        return INVALID
    if (item.get("type") not in POLICY["formats"] or type(item.get("id")) is not int
            or item["id"] <= 0 or not isinstance(item["reports"], dict)):
        return INVALID
    if item.get("policy") != POLICY["version"]:
        return "blocked", "POLICY_VERSION_MISMATCH"
    for kind, fields in item["reports"].items():
        if kind not in required:
            continue
        if kind in {"demo", "visual", "walkthrough"} and item["type"] != POLICY["media_format"]:
            return INVALID
        if not all(meaningful(fields.get(key)) for key in POLICY["content"][kind]):
            return INVALID
    proof = data.get("verified", {}).get(str(item["id"]))
    if not proof:
        return "pending", "verify_again"
    if proof["publisher"] != item["publisher"] or not meaningful(item["publisher"]):
        return INVALID
    if proof["digest"] != digest(item) or proof["categories"] != data["categories"]:
        return "pending", "verify_again"
    if proof.get("stack") != data.get("stack"):
        return STALE
    for kind in sorted(required.intersection(item["reports"], {"demo", "visual", "walkthrough"})):
        if error := check_media(data, kind, proof):
            return error


def digest(item):
    canonical = json.dumps(item, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def evidence(data):
    if not SHA.fullmatch(data["head_sha"]) or not SHA.fullmatch(data["comparison_base_sha"]):
        return INVALID
    if not meaningful(data["repository"]) or type(data["pr_number"]) is not int or data["pr_number"] < 1:
        return INVALID
    if data["head_sha"] != data["final_head"] or data["comparison_base_sha"] != data["final_base"]:
        return STALE
    if any(k not in POLICY["requirements"] for k in data["categories"]):
        return "review", "classify"
    required = reports_for(data)
    if "layer" in required and not data.get("stack"):
        return "blocked", "STACK_REQUIRED"
    if not required:
        return "not_applicable", "skip_recording" if "backend" in data["categories"] else "no_extra_report"
    found = set()
    seen = set()
    pending = None
    for item in data["artifacts"]:
        if item.get("source") != "native" or not required.intersection(item["reports"]):
            continue
        if item["id"] in seen or found.intersection(required.intersection(item["reports"])):
            return INVALID
        seen.add(item["id"])
        error = check_artifact(data, item, required)
        if error and error[0] == "blocked":
            return error
        pending = error or pending
        found.update(item["reports"])
    if not required <= found:
        return MISSING
    ordered = [key for key in POLICY["content"] if key in required]
    return pending or ("accepted", "+".join(ordered))


def decide(data):
    try:
        decision = preflight(data) or lifecycle(data)
        if decision:
            return decision
        plan = structure(data)
        if data["operation"] == "structure" or plan[0] != "accepted":
            return plan
        if data["operation"] != "evidence":
            return INVALID
        return evidence(data)
    except (KeyError, TypeError, AttributeError, IndexError, ValueError):
        return INVALID


def api(repo, path, many=False):
    command = ["gh", "api", "-H", "X-GitHub-Api-Version: 2026-03-10"]
    if many:
        command.extend(["--paginate", "--slurp"])
    result = subprocess.run(command + [f"repos/{repo}/{path}"], capture_output=True, timeout=30)
    if result.returncode:
        if b"HTTP 403" in result.stderr or b"HTTP 401" in result.stderr:
            raise PermissionError
        raise OSError
    value = json.loads(result.stdout)
    if not many:
        return value
    if not isinstance(value, list) or not value or not all(isinstance(page, list) for page in value):
        raise ValueError
    return [row for page in value for row in page]


def native_stack(repo, number):
    matches = [s for s in api(repo, "stacks", True) if s["open"]
               and any(p["number"] == number for p in s["pull_requests"])]
    if not matches:
        return None
    stack, = matches
    heads, parents = [], []
    trunk_sha = None
    for row in stack["pull_requests"]:
        pr = api(repo, f"pulls/{int(row['number'])}")
        if (pr["head"]["repo"]["full_name"] != repo or pr["head"]["sha"] != row["head"]["sha"]
                or pr["head"]["ref"] != row["head"]["ref"] or pr["number"] != row["number"]
                or (heads and pr["base"]["sha"] != heads[-1]["sha"])):
            raise ValueError
        parent = pr["base"]["sha"]
        head = pr["head"]["sha"]
        if not SHA.fullmatch(parent) or not SHA.fullmatch(head):
            raise ValueError
        comparison = api(repo, f"compare/{parent}...{head}?per_page=1")
        if comparison["status"] != "ahead" or comparison["merge_base_commit"]["sha"] != parent:
            return {"stack_id": None, "ordered_pr_heads": [], "parent_refs": []}
        trunk_sha = trunk_sha or parent
        parents.append(pr["base"]["ref"])
        heads.append({"number": row["number"], "sha": row["head"]["sha"], "ref": row["head"]["ref"]})
    return {"stack_id": stack["id"], "trunk": stack["base"]["ref"], "trunk_sha": trunk_sha,
            "ordered_pr_heads": heads, "parent_refs": parents, "ancestry_verified": True}


def parse_artifact(repo, number, row):
    # A labelled report is data. Never evaluate HTML or fetch URLs from a PR.
    body = row["body"].replace("\r\n", "\n").replace("\r", "\n")
    header, *sections = re.split(r"^## ([a-z_]+)[ \t]*$", body, flags=re.M)
    reports = {}
    for name, text in zip(sections[::2], sections[1::2], strict=True):
        pairs = re.findall(r"^- ([a-z_]+):[ \t]*(.+)$", text, re.M)
        if name in reports or len(dict(pairs)) != len(pairs):
            raise ValueError
        reports[name] = dict(pairs)
    base, = re.findall(r"^Base: ([a-f0-9]{40})$", header, re.M)
    return {"source": "native", "repository": repo, "pr_number": number, "id": row["id"],
            "type": row["type"], "commit_oid": row["commit_oid"], "base": base,
            "publisher": row["creator"]["login"], "policy": header.splitlines()[0],
            "reports": reports, "body_sha256": hashlib.sha256(row["body"].encode()).hexdigest()}


def github(repo, number, verification=None):
    from verify_pr import FIELD, sections

    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or number <= 0:
        raise ValueError
    path = f"pulls/{number}"
    pr = api(repo, path)
    fields = FIELD.findall(sections(pr["body"] or "")["Evidence"])
    if any(sum(k == name for k, _ in fields) != 1 for name in
           ("PR structure", "Evidence categories", "PR artifacts")):
        return "review", "complete_evidence_fields"
    plan, = [v for k, v in fields if k == "PR structure"]
    tags, = [v for k, v in fields if k == "Evidence categories"]
    kind, _, reason = plan.partition(" ")
    data = dict(operation="evidence", version=POLICY["version"], provider="verified",
                structure=kind, reason=reason, categories=[tag.strip() for tag in tags.split(",")],
                repository=repo, pr_number=number, head_sha=pr["head"]["sha"],
                comparison_base_sha=pr["base"]["sha"], stack=native_stack(repo, number))
    data["artifacts"] = []
    if any(k not in POLICY["requirements"] for k in data["categories"]):
        return "review", "classify"
    if structure(data)[0] == "accepted" and reports_for(data):
        rows = api(repo, path + "/artifacts", True)
        data["artifacts"] = [parse_artifact(repo, number, a) for a in rows
                             if a["name"].startswith("pr-evidence-")]
        if verification is not None and rows != api(repo, path + "/artifacts", True):
            return "pending", "verify_again"
    if data["stack"] != native_stack(repo, number):
        return STALE
    current = api(repo, path)
    if current["body"] != pr["body"]:
        return STALE
    data.update(final_head=current["head"]["sha"], final_base=current["base"]["sha"])
    if verification is not None:
        # Only a separate trusted caller supplies observations, never the PR body.
        keys = ("repository", "pr_number", "head_sha", "comparison_base_sha",
                "version", "structure", "categories", "stack")
        if any(verification[key] != data[key] for key in keys):
            return STALE
        if verification.get("classification_reviewed") is not True:
            return "review", "confirm_classification"
        data["verified"] = verification["verified"]
        data["media"] = verification.get("media", {})
    result = decide(data)
    if result[0] == "not_applicable" and verification is None:
        return "review", "confirm_classification"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--snapshot", type=Path)
    source.add_argument("--github", nargs=2, metavar=("OWNER/REPO", "NUMBER"))
    parser.add_argument("--verification", type=Path, help="Private trusted observations for --github")
    parser.add_argument("--advisory", action="store_true")
    args = parser.parse_args()
    if args.verification and not args.github:
        parser.error("--verification requires --github")
    try:
        if args.github:
            proof = json.loads(args.verification.read_text()) if args.verification else None
            result = github(args.github[0], int(args.github[1]), proof)
        else:
            result = decide(json.loads(args.snapshot.read_text()))
    except PermissionError:
        result = DENIED
    except (OSError, subprocess.TimeoutExpired):
        result = "blocked", "retry_read"
    except (KeyError, AttributeError, ValueError, TypeError, IndexError):
        result = INVALID
    outcome, action = result
    print(json.dumps({"outcome": outcome, "action": action}))
    if outcome in ("accepted", "not_applicable"):
        return 0
    if args.advisory:
        print(f"::warning::PR evidence {outcome} — {action}. See PR-SHEPHERD.md.")
        return 0
    return 1


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
