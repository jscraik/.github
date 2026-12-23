"""Check complete, missing, incomplete and stale OSV evidence."""

import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from osv_audit import audit_lock, database_url, evidence_row, identity, inventory, now, verify, write_json
from osv_inventory import (
    Lock,
    Target,
    npm_inventory,
    npm_sources,
    prepare_npm,
    prepare_pypi,
    require_prepared_npm,
    require_prepared_pypi,
    source_inventory,
)

INTEGRITY = "sha512-" + "A" * 86 + "=="


class CallerGuidanceTests(unittest.TestCase):
    def setUp(self) -> None:
        root = Path(__file__).resolve().parents[1]
        guide = (root / "OSV-AUDIT.md").read_text(encoding="utf-8")
        self.gate = guide.split("## Establish who controls the CI gate\n")[1].split("\n## ")[0]
        self.actions = self.gate.split("### GitHub Actions\n")[1]

    def test_required_rule_selects_a_specific_caller_revision(self) -> None:
        rule = json.loads(self.actions.split("```json\n")[1].split("```")[0])
        self.assertEqual(rule["type"], "workflows")
        [caller] = rule["parameters"]["workflows"]
        self.assertEqual(set(caller), {"repository_id", "path", "sha"})
        self.assertIs(type(caller["repository_id"]), int)
        self.assertGreater(caller["repository_id"], 0)
        self.assertRegex(caller["path"], r"^\.github/workflows/[\w-]+\.ya?ml$")
        self.assertNotEqual(caller["path"], ".github/workflows/dependency-audit.yml")
        self.assertRegex(caller["sha"], r"^[0-9a-f]{40}$")

    def test_candidate_owned_checks_are_advisory(self) -> None:
        text = " ".join(self.gate.split())
        self.assertIn("Treat a PR-editable caller as advisory", text)
        self.assertIn("A check name and publisher alone cannot prove which workflow ran", text)
        self.assertIn("missing or failed invocation blocks merging", text)
        self.assertNotIn("require the observed audit check", text)

    def test_required_caller_covers_pr_and_queue_events(self) -> None:
        self.assertIn("`pull_request`", self.actions)
        self.assertIn("`merge_group`", self.actions)
        self.assertIn("reviewed full SHA of the callee", self.actions)
        self.assertIn("propagate failures", self.actions)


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

    @patch("osv_audit.run_scanner")
    def test_no_registry_packages_rejected_before_scan_and_on_replay(self, scanner) -> None:
        for name, ecosystem in (("package-lock.json", "npm"), ("uv.lock", "PyPI")):
            local = frozenset({("root", "1")}) if ecosystem == "PyPI" else frozenset()
            lock = Lock(name, ecosystem, b"", frozenset(), local)
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, f"no registry packages.*{name}"):
                    audit_lock(lock, self.evidence, self.evidence, self.evidence, 1)
                self.assertFalse((self.evidence / "report-1.json").exists())
                write_json(self.report, {"lockfile": name, "packages": [], "exit": 0})
                with self.assertRaisesRegex(ValueError, f"no registry packages.*{name}"):
                    evidence_row(lock, self.report)
        scanner.assert_not_called()

    def test_complete_evidence_passes(self) -> None:
        verify(self.target, self.evidence)

    def test_npm_receipt_before_registry_validation_is_rejected(self) -> None:
        payload = json.loads(self.receipt.read_text())
        write_json(self.receipt, payload | {"schema": 1})
        with self.assertRaisesRegex(ValueError, "different candidate or audit contract"):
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


class RegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.inputs = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.url = "https://registry.npmjs.org/@scope/widget/-/widget-1.0.0.tgz"
        self.entry = {"name": "@scope/widget", "version": "1.0.0", "resolved": self.url, "integrity": INTEGRITY}
        self.metadata = {"name": "@scope/widget", "version": "1.0.0",
                         "dist": {"tarball": self.url, "integrity": INTEGRITY}}
        self.fetch = self.enterContext(patch("osv_inventory.subprocess.check_output"))
        self.fetch.return_value = json.dumps(self.metadata).encode()

    def candidate(self, version=3, **changes) -> Target:
        packages = {"node_modules/alias": self.entry | changes}
        data = {"lockfileVersion": version, "packages": packages}
        if version == 2:
            data["dependencies"] = {"alias": packages["node_modules/alias"] | {"version": "npm:@scope/widget@1.0.0"}}
        contents = json.dumps(data).encode()
        lock = Lock("package-lock.json", "npm", contents, frozenset(npm_inventory(contents)), frozenset())
        return Target("a" * 40, "a" * 40, (lock,))

    def test_v2_matches_nested_artifacts_before_deduplication(self) -> None:
        legacy = {"version": "1.0.0", "resolved": self.url, "integrity": INTEGRITY}
        data = {"lockfileVersion": 2, "packages": {"": {}, "node_modules/alias": self.entry,
                "node_modules/alias/node_modules/@scope/widget": self.entry},
                "dependencies": {"alias": legacy | {"version": "npm:@scope/widget@1.0.0",
                                                    "dependencies": {"@scope/widget": legacy}}}}
        self.assertEqual(npm_inventory(json.dumps(data).encode()), {("@scope/widget", "1.0.0")})
        for field in ("version", "resolved", "integrity"):
            with self.subTest(field=field), patch.dict(legacy, {field: "different"}):
                with self.assertRaisesRegex(ValueError, "legacy npm artifact mismatch"):
                    npm_inventory(json.dumps(data).encode())
        self.fetch.assert_not_called()

    def test_v2_requires_matching_locations(self) -> None:
        data = {"lockfileVersion": 2, "packages": {"node_modules/@scope/widget": self.entry}}
        for deps in ({}, {"extra": self.entry}, {"@scope/widget": self.entry | {"dependencies": []}}):
            with self.subTest(deps=deps), self.assertRaises(ValueError):
                npm_inventory(json.dumps(data | {"dependencies": deps}).encode())

    def test_scoped_alias_checked_once_and_reused_offline(self) -> None:
        candidate = self.candidate()
        prepare_npm(candidate, self.inputs)
        require_prepared_npm(candidate, self.inputs)
        self.fetch.assert_called_once()
        self.assertEqual(self.fetch.call_args.args[0][-1], "https://registry.npmjs.org/@scope%2Fwidget/1.0.0")

    def test_registry_mismatch_blocks_preparation(self) -> None:
        for version in (2, 3):
            for change in ({"resolved": self.url + ".other"}, {"integrity": "sha512-" + "B" * 86 + "=="}):
                with self.subTest(version=version, field=list(change)):
                    with self.assertRaisesRegex(ValueError, "tarball or integrity mismatch"):
                        prepare_npm(self.candidate(version, **change), self.inputs)
                    self.assertFalse((self.inputs / "npm-registry.json").exists())

    def test_registry_response_must_identify_requested_version(self) -> None:
        self.fetch.return_value = json.dumps(self.metadata | {"version": "1.0.1"}).encode()
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            prepare_npm(self.candidate(), self.inputs)

    def test_missing_integrity_rejected(self) -> None:
        del self.entry["integrity"]
        with self.assertRaises(ValueError):
            self.candidate()

    def test_offline_metadata_required_and_bound_to_artifact(self) -> None:
        with self.assertRaises(FileNotFoundError):
            require_prepared_npm(self.candidate(), self.inputs)
        prepare_npm(self.candidate(), self.inputs)
        with self.assertRaisesRegex(ValueError, "prepared npm"):
            require_prepared_npm(self.candidate(resolved=self.url + ".other"), self.inputs)

    def test_conflicting_duplicate_is_rejected_before_deduplication(self) -> None:
        packages = {"node_modules/a": self.entry, "node_modules/b": self.entry | {"resolved": self.url + ".other"}}
        with self.assertRaisesRegex(ValueError, "conflicting npm"):
            npm_inventory(json.dumps({"lockfileVersion": 3, "packages": packages}).encode())


class WorkspaceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.widget = {"version": "1.0.0", "integrity": INTEGRITY,
                       "resolved": "https://registry.npmjs.org/widget/-/widget-1.0.0.tgz"}
        self.packages = {
            "": {"workspaces": ["apps/*", "packages/*"]},
            "apps/site": {"name": "@example/site", "version": "0.5.0"},
            "packages/kit": {"version": "0.5.0"},
            "node_modules/@example/site": {"resolved": "apps/site", "link": True},
            "node_modules/kit": {"resolved": "packages/kit", "link": True},
            "apps/site/node_modules/widget": self.widget,
        }

    def contents(self, packages=None, version=3, **extra) -> bytes:
        data = {"lockfileVersion": version, "packages": self.packages if packages is None else packages}
        return json.dumps(data | extra).encode()

    def test_workspaces_and_links_are_local_and_nested_packages_are_checked(self) -> None:
        self.assertEqual(npm_sources(self.contents()), (
            {("widget", "1.0.0")}, {("@example/site", "0.5.0"), ("kit", "0.5.0")},
        ))

    def test_scanner_may_report_workspace_members(self) -> None:
        registry, local = npm_sources(self.contents())
        lock = Lock("package-lock.json", "npm", b"lock", frozenset(registry), frozenset(local))
        rows = [{"package": {"name": name, "version": version, "ecosystem": "npm"}}
                for name, version in registry | local]
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "report.json"
            for listed in (rows, [row for row in rows if row["package"]["name"] == "widget"]):
                write_json(report, {"lockfile": lock.name, "packages": listed, "exit": 0})
                self.assertEqual(evidence_row(lock, report)["package_versions"], 1)

    def test_registry_checks_still_apply_beside_workspaces(self) -> None:
        for changes in ({"resolved": None}, {"integrity": None}, {"resolved": "git+ssh://git@github.com/a/b.git"}):
            entry = {key: value for key, value in (self.widget | changes).items() if value is not None}
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                npm_inventory(self.contents(self.packages | {"apps/site/node_modules/widget": entry}))

    def test_unsupported_local_sources_are_rejected(self) -> None:
        link = {"link": True}
        cases = {
            "outside the workspaces": {"vendor/x": {"version": "1"},
                                       "node_modules/x": link | {"resolved": "vendor/x"}},
            "outside the repository": {"../x": {"version": "1"}, "node_modules/x": link | {"resolved": "../x"}},
            "deeper than the pattern": {"apps/a/b": {"version": "1"},
                                        "node_modules/x": link | {"resolved": "apps/a/b"}},
            "remote link": {"node_modules/x": link | {"resolved": "https://example.com/x"}},
            "missing member": {"node_modules/x": link | {"resolved": "apps/missing"}},
            "member without a link": {"apps/unlinked": {"version": "1"}},
            "member with a source": {"apps/site": {"version": "1", "resolved": self.widget["resolved"]}},
            "link flag on a member": {"apps/site": {"version": "1", "link": True}},
            "link with integrity": {"node_modules/kit": link | {"resolved": "packages/kit", "integrity": INTEGRITY}},
        }
        for name, changes in cases.items():
            with self.subTest(name=name), self.assertRaises(ValueError):
                npm_inventory(self.contents(self.packages | changes))
        with self.assertRaises(ValueError):
            npm_inventory(self.contents(self.packages | {"": {}}))

    def test_workspace_cannot_hide_a_registry_identity(self) -> None:
        member = {"apps/site": {"name": "widget", "version": "1.0.0"}}
        with self.assertRaisesRegex(ValueError, "shares a name and version"):
            npm_sources(self.contents(self.packages | member))

    def test_v2_legacy_tree_matches_workspaces(self) -> None:
        legacy = dict(self.widget)
        dependencies = {
            "@example/site": {"version": "file:apps/site", "dependencies": {"widget": legacy}},
            "kit": {"version": "file:packages/kit"},
        }
        self.assertEqual(npm_inventory(self.contents(version=2, dependencies=dependencies)), {("widget", "1.0.0")})
        for changed in ({"version": "file:apps/site"}, {"version": "file:vendor/kit"}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                npm_inventory(self.contents(version=2, dependencies=dependencies | {"kit": changed}))


class BundleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.inputs = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.url = "https://registry.npmjs.org/host/-/host-1.0.0.tgz"
        self.host = {"version": "1.0.0", "resolved": self.url, "integrity": INTEGRITY,
                     "bundleDependencies": ["direct"]}
        inside = {"inBundle": True, "version": "2.0.0"}
        self.packages = {
            "node_modules/host": self.host,
            "node_modules/host/node_modules/direct": inside | {"dependencies": {"indirect": "^2"}},
            "node_modules/host/node_modules/indirect": inside | {"peerDependencies": {"nested": "^2"}},
            "node_modules/host/node_modules/indirect/node_modules/nested": inside,
        }
        self.metadata = {"name": "host", "version": "1.0.0", "bundledDependencies": ["direct"],
                         "dist": {"tarball": self.url, "integrity": INTEGRITY}}
        self.fetch = self.enterContext(patch("osv_inventory.subprocess.check_output"))
        self.fetch.return_value = json.dumps(self.metadata).encode()

    def contents(self, packages=None, version=3, **extra) -> bytes:
        data = {"lockfileVersion": version, "packages": self.packages if packages is None else packages}
        return json.dumps(data | extra).encode()

    def candidate(self, packages=None) -> Target:
        contents = self.contents(packages)
        lock = Lock("package-lock.json", "npm", contents, frozenset(npm_inventory(contents)), frozenset())
        return Target("a" * 40, "a" * 40, (lock,))

    def test_declared_bundle_stays_in_the_scanned_inventory(self) -> None:
        self.assertEqual(npm_inventory(self.contents()), {
            ("host", "1.0.0"), ("direct", "2.0.0"), ("indirect", "2.0.0"), ("nested", "2.0.0"),
        })
        prepare_npm(self.candidate(), self.inputs)
        require_prepared_npm(self.candidate(), self.inputs)
        self.fetch.assert_called_once()

    def test_unproven_bundle_entries_are_rejected(self) -> None:
        inside = {"inBundle": True, "version": "1.0.0"}
        cases = {
            "undeclared": {"node_modules/host/node_modules/extra": inside},
            "not marked bundled": {"node_modules/host/node_modules/direct": {"version": "2.0.0"}},
            "parent without bundle": {"node_modules/host": {k: v for k, v in self.host.items()
                                                            if k != "bundleDependencies"}},
            "parent without integrity": {"node_modules/host": {k: v for k, v in self.host.items()
                                                               if k != "integrity"}},
            "outside the parent": {"node_modules/direct": inside},
            "missing parent": {"node_modules/gone/node_modules/direct": inside},
            "workspace parent": {"": {"workspaces": ["apps/*"]},
                                 "apps/site": {"version": "1", "bundleDependencies": ["direct"]},
                                 "node_modules/site": {"resolved": "apps/site", "link": True},
                                 "apps/site/node_modules/direct": inside},
            "integrity without source": {"node_modules/host/node_modules/direct": inside | {"integrity": INTEGRITY}},
        }
        for name, changes in cases.items():
            with self.subTest(name=name), self.assertRaises(ValueError):
                npm_inventory(self.contents(self.packages | changes))

    def test_lockfile_cannot_invent_a_bundle(self) -> None:
        for published in ([], ["other"], None):
            self.fetch.return_value = json.dumps(self.metadata | {"bundledDependencies": published}).encode()
            with self.subTest(published=published):
                with self.assertRaisesRegex(ValueError, "does not publish the locked bundle"):
                    prepare_npm(self.candidate(), self.inputs)
                self.assertFalse((self.inputs / "npm-registry.json").exists())

    def test_offline_replay_is_bound_to_bundled_versions(self) -> None:
        prepare_npm(self.candidate(), self.inputs)
        location = "node_modules/host/node_modules/direct"
        changed = self.packages | {location: self.packages[location] | {"version": "2.0.1"}}
        with self.assertRaisesRegex(ValueError, "prepared npm"):
            require_prepared_npm(self.candidate(changed), self.inputs)

    def test_v2_legacy_tree_matches_bundled_entries(self) -> None:
        packages = {key: self.packages[key] for key in list(self.packages)[:2]}
        direct = {"version": "2.0.0", "bundled": True}
        host = {"version": "1.0.0", "resolved": self.url, "integrity": INTEGRITY, "dependencies": {"direct": direct}}
        contents = self.contents(packages, 2, dependencies={"host": host})
        self.assertEqual(npm_inventory(contents), {("host", "1.0.0"), ("direct", "2.0.0")})
        direct["version"] = "2.0.1"
        with self.assertRaisesRegex(ValueError, "legacy npm artifact mismatch"):
            npm_inventory(self.contents(packages, 2, dependencies={"host": host}))


class PyPIRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.inputs = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.wheel = self.artifact("bdist_wheel", "example-1.whl", "a")
        self.source = self.artifact("sdist", "example-1.tar.gz", "b")
        self.fetch = self.enterContext(patch("osv_inventory.registry_json"))
        self.fetch.return_value = {
            "info": {"name": "Example_Name", "version": "1"},
            "urls": [self.wheel, self.source],
        }

    @staticmethod
    def artifact(kind, filename, digit):
        return {"packagetype": kind, "url": "https://files.pythonhosted.org/" + filename,
                "digests": {"sha256": digit * 64}, "size": 125}

    @staticmethod
    def record(item):
        return (f'{{ url = "{item["url"]}", hash = "sha256:{item["digests"]["sha256"]}", '
                f'size = {item["size"]} }}')

    def candidate(self, files=None) -> Target:
        contents = [
            '[[package]]', 'name = "local"', 'version = "1"', 'source = { editable = "." }',
            '[[package]]', 'name = "example-name"', 'version = "1"',
            'source = { registry = "https://pypi.org/simple" }',
        ]
        if files is None:
            files = f"sdist = {self.record(self.source)}\nwheels = [{self.record(self.wheel)}]"
        contents.append(files)
        lock = Lock("uv.lock", "PyPI", "\n".join(contents).encode(), frozenset({("example-name", "1")}),
                    frozenset({("local", "1")}))
        return Target("a" * 40, "a" * 40, (lock,))

    def test_release_artifacts_match_and_offline_replay_uses_no_network(self) -> None:
        candidate = self.candidate()
        prepare_pypi(candidate, self.inputs)
        require_prepared_pypi(candidate, self.inputs)
        self.fetch.assert_called_once_with("https://pypi.org/pypi/example-name/1/json")

    def test_every_wheel_and_source_field_must_match(self) -> None:
        for item in (self.wheel, self.source):
            for change in ({"url": item["url"] + ".other"}, {"digests": {"sha256": "c" * 64}}, {"size": 126}):
                with self.subTest(kind=item["packagetype"], field=list(change)):
                    record = self.record(item | change)
                    files = f"sdist = {record}" if item is self.source else f"wheels = [{self.record(item)}, {record}]"
                    with self.assertRaisesRegex(ValueError, "differs from PyPI"):
                        prepare_pypi(self.candidate(files), self.inputs)
                    self.assertFalse((self.inputs / "pypi-registry.json").exists())

    def test_artifact_type_and_release_identity_are_checked(self) -> None:
        with self.assertRaisesRegex(ValueError, "differs from PyPI"):
            prepare_pypi(self.candidate(f"sdist = {self.record(self.wheel)}"), self.inputs)
        self.fetch.return_value["info"]["version"] = "2"
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            prepare_pypi(self.candidate(), self.inputs)

    def test_missing_artifacts_and_invalid_size_block_preparation(self) -> None:
        for files in ("", "wheels = []", f'sdist = {self.record(self.source | {"size": 0})}'):
            with self.subTest(files=files), self.assertRaises(ValueError):
                prepare_pypi(self.candidate(files), self.inputs)
        self.fetch.assert_not_called()

    def test_missing_or_changed_offline_artifacts_block_replay(self) -> None:
        candidate = self.candidate()
        with self.assertRaises(FileNotFoundError):
            require_prepared_pypi(candidate, self.inputs)
        prepare_pypi(candidate, self.inputs)
        with self.assertRaisesRegex(ValueError, "prepared PyPI"):
            require_prepared_pypi(self.candidate(f"sdist = {self.record(self.source)}"), self.inputs)

    def test_legacy_python_and_mixed_receipts_are_rejected(self) -> None:
        candidate = self.candidate()
        npm = Lock("package-lock.json", "npm", b"lock", frozenset(), frozenset())
        mixed = Target(candidate.candidate, candidate.revision, (*candidate.locks, npm))
        for target, schema in ((candidate, 1), (mixed, 2)):
            write_json(self.inputs / "receipt.json", identity(target) | {"schema": schema})
            with self.assertRaisesRegex(ValueError, "different candidate or audit contract"):
                verify(target, self.inputs)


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
            "node_modules/alias": {"name": "@scope/widget", "version": "2", "resolved": registry + "a", "integrity": INTEGRITY},
            "node_modules/other/node_modules/@scope/widget": {"version": "1", "resolved": registry + "b", "integrity": INTEGRITY},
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
