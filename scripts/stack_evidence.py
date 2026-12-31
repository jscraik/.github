"""Bind verified OSV evidence to one live pull request edge."""

import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from urllib.parse import quote


def edge(repo, number, branch, base, head):
    if type(number) is not int or number <= 0 or not branch or not repo:
        raise ValueError("Missing layer identity")
    if not all(re.fullmatch("[0-9a-f]{40}", value) for value in (base, head)) or base == head:
        raise ValueError("Invalid layer revisions")
    data = [repo.lower(), number, branch, base, head]
    return hashlib.sha256(json.dumps(data, separators=(",", ":")).encode()).hexdigest()


def binding(project, pull):
    return edge(project["full_name"], pull["number"], pull["base"]["ref"],
                pull["base"]["sha"], pull["head"]["sha"])


def chain(project, pull, pulls):
    """Reject disconnected branches, shared heads, cycles and stale parents."""
    seen = set()
    while True:
        head, base = pull["head"], pull["base"]
        if (pull.get("draft") or head["repo"]["id"] != project["id"] or head["sha"] in seen
                or sum(p["head"]["sha"] == head["sha"] for p in pulls) != 1):
            raise ValueError("Ambiguous layer")
        seen.add(head["sha"])
        yield binding(project, pull)
        if base["ref"] == project["default_branch"]:
            return
        pull, = [p for p in pulls if p["head"]["ref"] == base["ref"]
                 and p["head"]["sha"] == base["sha"] and p["head"]["repo"]
                 and p["head"]["repo"]["id"] == project["id"]]


def protected_default(project, repo, pulls, pages, api):
    """Fetch effective rules once when a standalone PR could need evidence."""
    if all(required(project, pull, pulls) for pull in pulls):
        return False
    branch = quote(project["default_branch"], safe="")
    try:
        rules = pages(f"{repo}/rules/branches/{branch}")
        classic = api(f"{repo}/branches/{branch}")["protection"]["required_status_checks"]
        if "governance/osv" in classic["contexts"]:
            return True
        return any(check["context"] == "governance/osv"
                   for rule in rules if rule["type"] == "required_status_checks"
                   for check in rule["parameters"]["required_status_checks"])
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
        return True


def required(project, pull, pulls):
    """Check every non-default target and every parent of another open layer."""
    return (pull["base"]["ref"] != project["default_branch"]
            or any(p["base"]["ref"] == pull["head"].get("ref") for p in pulls))


def proof(project, pull, pulls, proofs, now=None):
    now = now or datetime.now(timezone.utc)
    try:
        keys = list(chain(project, pull, pulls))
        dates = [proofs[key] for key in keys]
        if all(type(d) is int and now.timestamp() < d <= now.timestamp() + 86400 for d in dates):
            expires = min(dates)
            return f"osv1:{keys[0]}:{expires}"
    except (KeyError, ValueError, TypeError, AttributeError):
        pass
    return None


def prior_expiry(runs, head, key, app, now=None):
    """Only the publisher can attest this exact edge. Never renew its TTL."""
    own = [r for r in runs if r.get("name") == "governance/osv"
           and (r.get("app") or {}).get("id") == app]
    if len(own) != 1 or type(app) is not int or app <= 0:
        return None
    run = own[0]
    if (run.get("head_sha") != head or run.get("status") != "completed"
            or run.get("conclusion") != "success"):
        return None
    value = run.get("external_id")
    match = isinstance(value, str) and re.fullmatch(f"osv1:{key}:([0-9]{{10}})", value)
    at = (now or datetime.now(timezone.utc)).timestamp()
    if match and at < int(match[1]) <= at + 86400:
        return int(match[1])
    return None
