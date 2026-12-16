"""Check complete, missing, incomplete and stale OSV evidence."""

import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from osv_audit import database_url, evidence_row, identity, inventory, now, verify, write_json
from osv_inventory import Lock, Target, npm_inventory, source_inventory


class AuditEvidenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.evidence = Path(self.enterContext(tempfile.TemporaryDirectory()))
        lock = Lock("package-lock.json", "npm", b"lock", frozenset({("example", "1.0.0")}), frozenset())
        self.target = Target("a" * 40, "b" * 40, (lock,))
        self.report = self.evidence / "report-0.json"
        self.receipt = self.evidence / "receipt.json"
        row = {"package": {"name": "example", "version": "1.0.0", "ecosystem": "npm"}}
        write_json(self.report, {"lockfile": lock.name, "packages": [row], "exit": 0})
        snapshot = {"source": database_url("npm"), "sha256": "c" * 64, "updated_at": now().isoformat()}
        write_json(self.receipt, identity(self.target) | {
            "advisory": {"npm": snapshot}, "scanned_at": now().isoformat(),
            "lockfiles": inventory(self.target, self.evidence),
        })

    def test_complete_evidence_passes(self) -> None:
        verify(self.target, self.evidence)

    def test_editable_root_counts_only_toward_scanner_exit(self) -> None:
        lock = Lock("uv.lock", "PyPI", b"lock", frozenset({("dep", "2")}), frozenset({("root", "1")}))
        root = {"package": {"name": "root", "version": "1", "ecosystem": "PyPI"},
                "vulnerabilities": [{"id": "LOCAL"}]}
        dep = {"package": {"name": "dep", "version": "2", "ecosystem": "PyPI"}}
        report = {"lockfile": lock.name, "packages": [root, dep], "exit": 1}
        write_json(self.report, report)
        self.assertEqual(evidence_row(lock, self.report)["findings"], [])
        write_json(self.report, report | {"exit": 0})
        with self.assertRaisesRegex(ValueError, "scanner exit disagree"):
            evidence_row(lock, self.report)
        dep["vulnerabilities"] = [{"id": "REGISTRY"}]
        write_json(self.report, report)
        self.assertEqual(evidence_row(lock, self.report)["findings"], ["REGISTRY"])

    def test_missing_report_fails(self) -> None:
        self.report.unlink()
        with self.assertRaises(FileNotFoundError):
            verify(self.target, self.evidence)

    def test_incomplete_report_fails(self) -> None:
        write_json(self.report, {"lockfile": "package-lock.json", "packages": [], "exit": 0})
        with self.assertRaisesRegex(ValueError, "incomplete OSV inventory"):
            verify(self.target, self.evidence)

    def test_expired_snapshot_fails(self) -> None:
        payload = json.loads(self.receipt.read_text())
        payload["advisory"]["npm"]["updated_at"] = (now() - timedelta(hours=25)).isoformat()
        write_json(self.receipt, payload)
        with self.assertRaisesRegex(ValueError, "stale"):
            verify(self.target, self.evidence)

    def test_wrong_candidate_fails(self) -> None:
        other = Target("c" * 40, self.target.revision, self.target.locks)
        with self.assertRaisesRegex(ValueError, "different candidate"):
            verify(other, self.evidence)

    def test_wrong_merge_revision_fails(self) -> None:
        other = Target(self.target.candidate, "d" * 40, self.target.locks)
        with self.assertRaisesRegex(ValueError, "different candidate"):
            verify(other, self.evidence)

    def test_modified_report_fails(self) -> None:
        self.report.write_text(self.report.read_text() + "\n")
        with self.assertRaisesRegex(ValueError, "scan artifacts"):
            verify(self.target, self.evidence)


class InventoryTests(unittest.TestCase):
    def test_npm_requires_explicit_public_registry_provenance(self) -> None:
        for version in (2, 3):
            with self.subTest(version=version):
                entry = {"version": "1.0.0"}
                value = {"lockfileVersion": version, "packages": {"node_modules/widget": entry}}
                with self.assertRaisesRegex(ValueError, "requires a resolved URL"):
                    npm_inventory(json.dumps(value).encode())
                entry["resolved"] = "https://other.example/widget.tgz"
                with self.assertRaisesRegex(ValueError, "unsupported npm"):
                    npm_inventory(json.dumps(value).encode())

    def test_npm_aliases_and_distinct_versions(self) -> None:
        registry = "https://registry.npmjs.org/"
        packages = {
            "": {"name": "local", "version": "1.0.0"},
            "node_modules/alias": {"name": "@scope/widget", "version": "2", "resolved": registry + "a"},
            "node_modules/other/node_modules/@scope/widget": {"version": "1", "resolved": registry + "b"},
        }
        value = {"lockfileVersion": 3, "packages": packages}
        self.assertEqual(npm_inventory(json.dumps(value).encode()), {("@scope/widget", "1"), ("@scope/widget", "2")})

    def test_local_python_root_is_recorded(self) -> None:
        packages = [
            {"name": "local", "version": "1", "source": {"editable": "."}},
            {"name": "Example_Name", "version": "2", "source": {"registry": "https://pypi.org/simple"}},
        ]
        self.assertEqual(source_inventory(packages), ({("example-name", "2")}, {("local", "1")}))


if __name__ == "__main__":
    unittest.main()
