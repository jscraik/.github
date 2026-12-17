"""Prepare OSV inputs, scan committed lockfiles offline, and verify evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from email.parser import Parser
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

from osv_inventory import (
    Lock,
    Target,
    array,
    object_value,
    package,
    prepare_npm,
    prepare_pypi,
    require_prepared_npm,
    require_prepared_pypi,
    string,
    target,
)

VERSION = "2.7.1"
MAX_AGE = timedelta(hours=24)
ASSETS = {
    ("Linux", "x86_64"): ("linux_amd64", "fb7dab19a8bd9bbe5c3189f09d4b7ee1820c9553a23bac202648a56efd2f6ee8"),
    ("Linux", "aarch64"): ("linux_arm64", "983d22fbad9724514e3fcc6acc83b5fa64c5ffa6b0d9f510028f22c1b223ff81"),
    ("Darwin", "x86_64"): ("darwin_amd64", "b8420d5485ba792626315f1bf9a5a2046e971d38eea75bf9090c38852dbc3b1b"),
    ("Darwin", "arm64"): ("darwin_arm64", "b22c02877a811c8f78956e8643efa554932b7378f590d13f8e97d4e9448a29f3"),
}


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def now() -> datetime:
    return datetime.now(UTC)


def download(url: str, path: Path) -> str:
    command = (
        "curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
        "--connect-timeout", "30", "--max-time", "300", "--dump-header", "-", "-o", str(path), url,
    )
    result = subprocess.run(command, check=True, stdout=subprocess.PIPE, text=True, timeout=310)
    headers = result.stdout.strip().split("\n\n")[-1].partition("\n")[2]
    return string(Parser().parsestr(headers).get("Last-Modified")) if path.name == "all.zip" else ""


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, sort_keys=True) + "\n", encoding="utf-8")


def database_url(ecosystem: str) -> str:
    return f"https://osv-vulnerabilities.storage.googleapis.com/{ecosystem}/all.zip"


def database_path(inputs: Path, ecosystem: str) -> Path:
    return inputs / "osv-scalibr" / ecosystem / "all.zip"


def require_fresh(value: Any, at: datetime) -> None:
    updated = datetime.fromisoformat(string(value))
    if updated.tzinfo is None or not timedelta() <= at - updated <= MAX_AGE:
        raise ValueError("OSV advisory snapshot is stale or has an invalid timestamp")


def checked_binary(inputs: Path) -> Path:
    binary = inputs / "osv-scanner"
    _, expected = ASSETS[platform.system(), platform.machine()]
    if digest(binary) != expected:
        raise ValueError("OSV-Scanner checksum mismatch")
    return binary


def prepare_database(inputs: Path, ecosystem: str) -> dict[str, str]:
    path = database_path(inputs, ecosystem)
    path.parent.mkdir(parents=True)
    url = database_url(ecosystem)
    updated = parsedate_to_datetime(download(url, path)).isoformat()
    require_fresh(updated, now())
    return {"source": url, "updated_at": updated, "sha256": digest(path)}


def prepare(inputs: Path, candidate: Target) -> None:
    inputs.mkdir(parents=True)
    prepare_npm(candidate, inputs)
    prepare_pypi(candidate, inputs)
    ecosystems = {lock.ecosystem for lock in candidate.locks}
    asset, _ = ASSETS[platform.system(), platform.machine()]
    url = f"https://github.com/google/osv-scanner/releases/download/v{VERSION}/osv-scanner_{asset}"
    download(url, inputs / "osv-scanner")
    checked_binary(inputs).chmod(0o700)
    snapshots = {name: prepare_database(inputs, name) for name in sorted(ecosystems)}
    write_json(inputs / "snapshots.json", snapshots)


def validate_snapshot(name: str, data: Any, at: datetime) -> dict[str, str]:
    value = object_value(data)
    if set(value) != {"source", "updated_at", "sha256"} or value["source"] != database_url(name):
        raise ValueError("OSV advisory source metadata is incomplete")
    if len(bytes.fromhex(string(value["sha256"]))) != 32:
        raise ValueError("invalid OSV advisory checksum")
    require_fresh(value["updated_at"], at)
    return value


def snapshots(data: Any, ecosystems: set[str], at: datetime) -> dict[str, dict[str, str]]:
    entries = object_value(data)
    if set(entries) != ecosystems:
        raise ValueError("OSV advisory metadata does not cover the selected ecosystems")
    return {name: validate_snapshot(name, entries[name], at) for name in sorted(ecosystems)}


def prepared_snapshots(inputs: Path, ecosystems: set[str]) -> dict[str, dict[str, str]]:
    entries = snapshots(json.loads((inputs / "snapshots.json").read_text()), ecosystems, now())
    for name, entry in entries.items():
        if digest(database_path(inputs, name)) != entry["sha256"]:
            raise ValueError("prepared OSV advisory checksum mismatch")
    return entries


def report_rows(report: Path, lock_path: Path) -> list[Any]:
    [result] = array(object_value(json.loads(report.read_text()))["results"])
    source = object_value(object_value(result)["source"])
    if source["type"] != "lockfile" or Path(string(source["path"])) != lock_path:
        raise ValueError("OSV report does not identify the selected lockfile")
    return array(result["packages"])


def package_row(row: Any, ecosystem: str) -> tuple[tuple[str, str], list[str]]:
    entry = object_value(row)
    record = object_value(entry["package"])
    if record["ecosystem"] != ecosystem:
        raise ValueError("unexpected OSV report ecosystem")
    ids = [string(object_value(item)["id"]) for item in array(entry.get("vulnerabilities", []))]
    groups = array(entry.get("groups", []))
    if groups and not ids:
        raise ValueError("OSV groups are present without findings")
    return package(record["name"], record["version"], ecosystem), ids


def require_registry_packages(lock: Lock) -> None:
    if not lock.packages:
        raise ValueError(f"no registry packages to audit in {lock.name!r}")


def report_inventory(lock: Lock, rows: list[Any], status: int) -> list[str]:
    require_registry_packages(lock)
    parsed = [package_row(row, lock.ecosystem) for row in rows]
    observed = {key for key, _ in parsed} - lock.local
    if observed != lock.packages:
        raise ValueError(f"incomplete OSV inventory for {lock.name!r}")
    # The scanner counts editable roots in its exit status, even outside registry coverage.
    if status != int(any(ids for _, ids in parsed)):
        raise ValueError("OSV report and scanner exit disagree")
    return sorted({identifier for key, ids in parsed if key in lock.packages for identifier in ids})


def audit_lock(lock: Lock, inputs: Path, evidence: Path, scratch: Path, index: int) -> None:
    require_registry_packages(lock)
    source = scratch / lock.name
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(lock.contents)
    raw = scratch / "scanner.json"
    config = scratch / "osv-scanner.toml"
    config.touch()
    status = run_scanner(inputs, config, source, raw)
    if status not in (0, 1):
        raise ValueError(f"OSV-Scanner failed for {lock.name!r} with exit {status}")
    rows = report_rows(raw, source)
    write_json(evidence / f"report-{index}.json", {"lockfile": lock.name, "packages": rows, "exit": status})


def run_scanner(inputs: Path, config: Path, source: Path, raw: Path) -> int:
    command = (
        str(inputs / "osv-scanner"), "scan", "source", "--offline", "--all-packages",
        "--format=json", f"--config={config}", f"--lockfile={source}", f"--output-file={raw}",
    )
    env = os.environ | {"OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY": str(inputs)}
    return subprocess.run(command, capture_output=True, env=env, timeout=120).returncode


def evidence_row(lock: Lock, report: Path) -> dict[str, Any]:
    data = object_value(json.loads(report.read_text()))
    if data["lockfile"] != lock.name or type(data["exit"]) is not int:
        raise ValueError("OSV report has invalid lockfile or exit metadata")
    findings = report_inventory(lock, array(data["packages"]), data["exit"])
    return {
        "path": lock.name, "ecosystem": lock.ecosystem, "lock_sha256": lock.sha256,
        "report_sha256": digest(report), "package_versions": len(lock.packages),
        "local_roots": [list(root) for root in sorted(lock.local)], "findings": findings,
    }


def inventory(candidate: Target, evidence: Path) -> list[dict[str, Any]]:
    return [evidence_row(lock, evidence / f"report-{index}.json") for index, lock in enumerate(candidate.locks)]


def identity(candidate: Target) -> dict[str, str | int]:
    schema = 3 if any(lock.ecosystem == "PyPI" for lock in candidate.locks) else 2
    return {"schema": schema, "candidate": candidate.candidate, "revision": candidate.revision, "scanner": VERSION}


def scan(candidate: Target, inputs: Path, evidence: Path) -> None:
    require_prepared_npm(candidate, inputs)
    require_prepared_pypi(candidate, inputs)
    checked_binary(inputs)
    advisory = prepared_snapshots(inputs, {lock.ecosystem for lock in candidate.locks})
    evidence.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="shared-osv-") as directory:
        for index, lock in enumerate(candidate.locks):
            audit_lock(lock, inputs, evidence, Path(directory), index)
    receipt = identity(candidate) | {
        "advisory": advisory, "scanned_at": now().isoformat(), "lockfiles": inventory(candidate, evidence),
    }
    write_json(evidence / "receipt.json", receipt)


def verify(candidate: Target, evidence: Path) -> None:
    receipt = object_value(json.loads((evidence / "receipt.json").read_text()))
    if not all(receipt.get(key) == value for key, value in identity(candidate).items()):
        raise ValueError("OSV receipt is for a different candidate or audit contract")
    verify_snapshot_dates(candidate, receipt)
    rows = inventory(candidate, evidence)
    if receipt["lockfiles"] != rows:
        raise ValueError("OSV receipt does not match the scan artifacts")
    for row in rows:
        if row["findings"]:
            raise ValueError(f"OSV advisories in {row['path']!r}: {row['findings']!r}")
    print(f"OSV verified {sum(row['package_versions'] for row in rows)} locked package versions")


def verify_snapshot_dates(candidate: Target, receipt: dict[str, Any]) -> None:
    at = now()
    scanned = datetime.fromisoformat(string(receipt["scanned_at"]))
    if scanned.tzinfo is None or scanned > at:
        raise ValueError("invalid scan timestamp")
    advisory = snapshots(receipt["advisory"], {lock.ecosystem for lock in candidate.locks}, at)
    if any(datetime.fromisoformat(entry["updated_at"]) > scanned for entry in advisory.values()):
        raise ValueError("OSV advisory snapshot postdates the scan")


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "scan", "verify", "run"))
    parser.add_argument("--repository", type=Path, default=Path.cwd())
    parser.add_argument("--candidate")
    parser.add_argument("--inputs", type=Path)
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    if args.action in {"prepare", "scan"} and args.inputs is None:
        parser.error("--inputs is required")
    if args.action != "prepare" and args.evidence is None:
        parser.error("--evidence is required")
    return args


def execute(args: argparse.Namespace) -> None:
    candidate = target(args.repository.resolve(), args.candidate)
    if args.action == "prepare":
        prepare(args.inputs.resolve(), candidate)
        return
    evidence = args.evidence.resolve()
    if args.action == "run":
        scan_online(candidate, evidence)
    elif args.action == "scan":
        scan(candidate, args.inputs.resolve(), evidence)
    verify(candidate, evidence)


def scan_online(candidate: Target, evidence: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="shared-osv-inputs-") as directory:
        inputs = Path(directory) / "inputs"
        prepare(inputs, candidate)
        scan(candidate, inputs, evidence)


def main() -> int:
    try:
        execute(arguments())
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(f"OSV audit blocked: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
