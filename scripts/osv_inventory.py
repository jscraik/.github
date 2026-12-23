"""Read the dependency inventory of supported lockfiles."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote, urlsplit

LOCK_FORMATS = {"uv.lock": "PyPI", "package-lock.json": "npm"}
UNSUPPORTED_LOCKS = {
    "bun.lock", "bun.lockb", "Cargo.lock", "composer.lock", "deno.lock", "Gemfile.lock",
    "go.sum", "npm-shrinkwrap.json", "Pipfile.lock", "pnpm-lock.yaml", "poetry.lock", "yarn.lock",
}
REVISION = re.compile(r"[0-9a-f]{40}")
Package = tuple[str, str]


@dataclass(frozen=True)
class Lock:
    name: str
    ecosystem: str
    contents: bytes
    packages: frozenset[Package]
    local: frozenset[Package]

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.contents).hexdigest()


@dataclass(frozen=True)
class Target:
    candidate: str
    revision: str
    locks: tuple[Lock, ...]


def object_value(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("expected an object")
    return value


def array(value: Any) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError("expected an array")
    return value


def string(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError("expected a nonempty string")
    return value


def package(name: Any, version: Any, ecosystem: str) -> Package:
    name = string(name)
    if ecosystem == "PyPI":
        name = re.sub(r"[-_.]+", "-", name).lower()
    return name, string(version)


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(("git", "-C", str(root), *args), timeout=30)


def tracked_locks(root: Path, revision: str) -> set[str]:
    tracked = git(root, "ls-tree", "-r", "-z", "--name-only", revision).decode().split("\0")
    unsupported = [name for name in tracked if PurePosixPath(name).name in UNSUPPORTED_LOCKS]
    if unsupported:
        raise ValueError(f"unsupported lockfile formats: {unsupported!r}")
    return {name for name in tracked if PurePosixPath(name).name in LOCK_FORMATS}


def declared_locks(root: Path, revision: str) -> list[str]:
    policy = object_value(json.loads(git(root, "show", f"{revision}:.osv-audit.json")))
    if set(policy) != {"lockfiles"}:
        raise ValueError("expected lockfiles in .osv-audit.json")
    names = [string(name) for name in array(policy["lockfiles"])]
    if not names or len(set(names)) != len(names):
        raise ValueError("expected a nonempty lockfile list without duplicates")
    if set(names) != tracked_locks(root, revision):
        raise ValueError("declared lockfiles differ from the tracked inventory")
    return sorted(names)


def source_inventory(entries: list[Any]) -> tuple[set[Package], set[Package]]:
    registry: set[Package] = set()
    local: set[Package] = set()
    for entry in map(object_value, entries):
        key = package(entry["name"], entry["version"], "PyPI")
        source = entry["source"]
        if source == {"registry": "https://pypi.org/simple"}:
            registry.add(key)
        elif source in ({"editable": "."}, {"virtual": "."}):
            local.add(key)
        else:
            raise ValueError("unsupported uv lockfile package source")
    return registry, local


def npm_package(location: str, entry: dict[str, Any]) -> Package:
    if "resolved" not in entry:
        raise ValueError(f"{location!r} requires a resolved URL to verify the public npm registry")
    source = urlsplit(string(entry["resolved"]))
    if source.scheme != "https" or source.netloc != "registry.npmjs.org":
        raise ValueError("unsupported npm lockfile package source")
    _, marker, name = f"/{location}".rpartition("/node_modules/")
    if not marker:
        raise ValueError("unsupported npm package location")
    return package(entry.get("name", name), entry["version"], "npm")


def workspace_path(location: str, patterns: list[str]) -> bool:
    """Accept a repository directory that the root package declares as a workspace."""
    parts = location.split("/")
    if "\\" in location or {"", ".", "..", "node_modules"} & set(parts):
        return False
    return any(
        len(parts) == len(wanted) and all(map(fnmatchcase, parts, wanted))
        for wanted in (pattern.removeprefix("./").rstrip("/").split("/") for pattern in patterns)
    )


def npm_workspaces(entries: dict[str, Any]) -> tuple[dict[str, str], set[str]]:
    """Return workspace link locations with their targets, and the workspace member locations."""
    root = object_value(entries.get("", {}))
    patterns = [string(pattern) for pattern in array(root.get("workspaces", []))]
    links, members = {}, set()
    for location, value in entries.items():
        entry = object_value(value)
        if location.startswith("node_modules/") and entry.get("link") is True:
            member = string(entry.get("resolved"))
            if (set(entry) - {"resolved", "link", "dev", "optional", "peer", "devOptional"}
                    or not workspace_path(member, patterns) or member not in entries):
                raise ValueError(f"unsupported npm link at {location!r}")
            links[location] = member
    for member in links.values():
        if {"resolved", "integrity", "link"} & set(object_value(entries[member])):
            raise ValueError(f"unsupported npm workspace at {member!r}")
        members.add(member)
    return links, members


def workspace_packages(entries: dict[str, Any]) -> set[Package]:
    """Identify versioned workspace members, which the scanner reports beside registry packages."""
    _, members = npm_workspaces(entries)
    return {
        package(entries[member].get("name", PurePosixPath(member).name), entries[member]["version"], "npm")
        for member in members if "version" in entries[member]
    }


def without_artifact(entry: dict[str, Any]) -> bool:
    return entry.get("inBundle") is True and not {"resolved", "integrity", "link"} & set(entry)


def bundle_owner(location: str, entries: dict[str, Any]) -> str:
    """Return the installed package whose tarball would carry a bundled location."""
    owner = location.rpartition("/node_modules/")[0]
    while owner and object_value(entries.get(owner)).get("inBundle") is True:
        owner = owner.rpartition("/node_modules/")[0]
    if "/node_modules/" not in f"/{owner}":
        raise ValueError(f"bundled npm package has no registry parent at {location!r}")
    return owner


def bundle_resolution(entries: dict[str, Any], owner: str, start: str, name: str) -> str | None:
    """Resolve a dependency name the way Node does, without leaving the owning package."""
    while True:
        location = f"{start}/node_modules/{name}"
        if location in entries:
            return location
        if start == owner:
            return None
        start = start.rpartition("/node_modules/")[0]


def declared_bundle(entries: dict[str, Any], owner: str) -> set[str]:
    """Follow the owner's bundleDependencies, then what those bundled packages depend on."""
    pending = [(owner, string(name)) for name in array(entries[owner].get("bundleDependencies", []))]
    reached: set[str] = set()
    while pending:
        start, name = pending.pop()
        location = bundle_resolution(entries, owner, start, name)
        if location is None or location in reached or object_value(entries[location]).get("inBundle") is not True:
            continue
        reached.add(location)
        for field in ("dependencies", "optionalDependencies", "peerDependencies"):
            pending += [(location, child) for child in object_value(entries[location].get(field, {}))]
    return reached


def npm_bundles(entries: dict[str, Any]) -> dict[str, tuple[str, Package]]:
    """Map each bundled location without its own artifact to its owner and identity."""
    bundles, declared = {}, {}
    for location, entry in entries.items():
        if not location or not without_artifact(object_value(entry)):
            continue
        owner = bundle_owner(location, entries)
        if owner not in declared:
            declared[owner] = declared_bundle(entries, owner)
        if location not in declared[owner]:
            raise ValueError(f"undeclared bundled npm package at {location!r}")
        name = location.rpartition("/node_modules/")[2]
        bundles[location] = owner, package(entry.get("name", name), entry["version"], "npm")
    return bundles


def check_legacy_dependencies(entries: dict[str, Any], dependencies: Any) -> None:
    """Match each npm 6 record to its physical install location before deduplication."""
    links, members = npm_workspaces(entries)
    bundles = npm_bundles(entries)
    remaining = set(entries) - {""} - members
    pending = [("", dependencies)]
    while pending:
        prefix, children = pending.pop()
        for name, value in object_value(children).items():
            if not re.fullmatch(r"(?:@[\w.-]+/)?[\w~-][\w.~-]*", name):
                raise ValueError("invalid legacy npm dependency name")
            location = f"{prefix}node_modules/{name}"
            if location not in remaining:
                raise ValueError(f"unexpected legacy npm dependency at {location!r}")
            remaining.remove(location)
            legacy = object_value(value)
            if location in links:
                if legacy.get("version") != f"file:{links[location]}" or "resolved" in legacy:
                    raise ValueError(f"legacy npm workspace mismatch at {location!r}")
                if "dependencies" in legacy:
                    pending.append((links[location] + "/", legacy["dependencies"]))
                continue
            entry = entries[location]
            actual, version = bundles[location][1] if location in bundles else npm_package(location, entry)
            expected = version if actual == name else f"npm:{actual}@{version}"
            if (legacy.get("version") != expected or legacy.get("resolved") != entry.get("resolved")
                    or legacy.get("integrity") != entry.get("integrity")):
                raise ValueError(f"legacy npm artifact mismatch at {location!r}")
            if "dependencies" in legacy:
                pending.append((location + "/", legacy["dependencies"]))
    if remaining:
        raise ValueError("incomplete legacy npm dependency map")


def npm_artifacts(contents: bytes) -> dict[Package, tuple[str, str]]:
    data = object_value(json.loads(contents))
    if data["lockfileVersion"] not in (2, 3):
        raise ValueError("expected npm lockfile version 2 or 3")
    entries = object_value(data["packages"])
    links, members = npm_workspaces(entries)
    bundles = npm_bundles(entries)
    artifacts = {}
    for location, entry in entries.items():
        if not location or location in links or location in members or location in bundles:
            continue
        key = npm_package(location, object_value(entry))
        integrity = string(entry.get("integrity"))
        if not re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==", integrity):
            raise ValueError(f"expected SHA-512 integrity for {location!r}")
        artifact = (entry["resolved"], integrity)
        if artifacts.setdefault(key, artifact) != artifact:
            raise ValueError(f"conflicting npm artifacts for {key!r}")
    if data["lockfileVersion"] == 2:
        check_legacy_dependencies(entries, data.get("dependencies", {}))
    return artifacts


def npm_bundled(contents: bytes) -> dict[Package, tuple[set[str], set[Package]]]:
    """Group bundled declarations and identities by the registry package that ships them."""
    entries = object_value(object_value(json.loads(contents))["packages"])
    owners: dict[Package, tuple[set[str], set[Package]]] = {}
    for owner, identity in npm_bundles(entries).values():
        declared, packages = owners.setdefault(npm_package(owner, entries[owner]), (set(), set()))
        declared.update(entries[owner]["bundleDependencies"])
        packages.add(identity)
    return owners


def npm_inventory(contents: bytes) -> set[Package]:
    bundled = (packages for _, packages in npm_bundled(contents).values())
    return set(npm_artifacts(contents)).union(*bundled)


def npm_sources(contents: bytes) -> tuple[set[Package], set[Package]]:
    registry = npm_inventory(contents)
    local = workspace_packages(object_value(object_value(json.loads(contents))["packages"]))
    if registry & local:
        raise ValueError("npm workspace shares a name and version with a registry package")
    return registry, local


def registry_json(url: str) -> dict[str, Any]:
    command = ("curl", "-q", "-fsS", "--max-time", "20", "--retry", "2", "--max-filesize", "8388608", url)
    return object_value(json.loads(subprocess.check_output(command, timeout=70)))


def registry_version(key: Package) -> dict[str, Any]:
    name, version = key
    if not re.fullmatch(r"(?:@[\w.-]+/)?[\w~-][\w.~-]*", name) or not re.fullmatch(r"\d[\w.+-]*", version):
        raise ValueError(f"invalid npm registry identity {key!r}")
    url = f"https://registry.npmjs.org/{quote(name, safe='@')}/{quote(version, safe='')}"
    metadata = registry_json(url)
    if (metadata["name"], metadata["version"]) != key:
        raise ValueError(f"npm registry identity mismatch for {key!r}")
    return metadata


def registry_artifact(key: Package, bundled: set[str]) -> tuple[str, str]:
    """Return the published artifact after checking any bundle the lockfile claims for it."""
    metadata = registry_version(key)
    published = metadata.get("bundleDependencies", metadata.get("bundledDependencies", []))
    if published is True:
        published = list(object_value(metadata.get("dependencies", {})))
    if not bundled <= set(map(string, array(published or []))):
        raise ValueError(f"npm registry does not publish the locked bundle of {key!r}")
    dist = object_value(metadata["dist"])
    return string(dist["tarball"]), string(dist["integrity"])


def npm_manifest(candidate: Target) -> list[list[Any]]:
    artifacts: dict[Package, tuple[str, str]] = {}
    bundles: dict[Package, tuple[set[str], set[Package]]] = {}
    for lock in candidate.locks:
        if lock.ecosystem != "npm":
            continue
        for key, artifact in npm_artifacts(lock.contents).items():
            if artifacts.setdefault(key, artifact) != artifact:
                raise ValueError(f"conflicting npm artifacts for {key!r}")
        for key, (declared, packages) in npm_bundled(lock.contents).items():
            merged = bundles.setdefault(key, (set(), set()))
            merged[0].update(declared)
            merged[1].update(packages)
    rows: list[list[Any]] = []
    for key, artifact in sorted(artifacts.items()):
        rows.append([*key, *artifact])
        if key in bundles:
            declared, packages = bundles[key]
            rows[-1] += [sorted(declared), [list(item) for item in sorted(packages)]]
    return rows


def prepare_npm(candidate: Target, inputs: Path) -> None:
    manifest = npm_manifest(candidate)
    if not manifest:
        return
    keys = [(row[0], row[1]) for row in manifest]
    bundled = [set(row[4]) if len(row) > 4 else set() for row in manifest]
    with ThreadPoolExecutor(max_workers=8) as pool:
        for row, trusted in zip(manifest, pool.map(registry_artifact, keys, bundled), strict=True):
            if tuple(row[2:4]) != trusted:
                raise ValueError(f"npm registry tarball or integrity mismatch for {row[:2]!r}")
    (inputs / "npm-registry.json").write_text(json.dumps(manifest), encoding="utf-8")


def require_prepared_npm(candidate: Target, inputs: Path) -> None:
    manifest = npm_manifest(candidate)
    if manifest and json.loads((inputs / "npm-registry.json").read_text()) != manifest:
        raise ValueError("prepared npm registry metadata differs from the lockfiles")


PythonArtifact = tuple[str, str, str, int]


def python_artifact(kind: str, url: Any, digest: Any, size: Any) -> PythonArtifact:
    if type(size) is not int or size <= 0 or not re.fullmatch(r"sha256:[a-f0-9]{64}", string(digest)):
        raise ValueError("invalid PyPI artifact hash or size")
    if not string(url).startswith("https://files.pythonhosted.org/"):
        raise ValueError("expected a public PyPI artifact URL")
    return kind, url, digest, size


def locked_artifacts(entry: dict[str, Any]) -> set[PythonArtifact]:
    files = [("bdist_wheel", object_value(item)) for item in array(entry.get("wheels", []))]
    if "sdist" in entry:
        files.append(("sdist", object_value(entry["sdist"])))
    if not files:
        raise ValueError("missing PyPI release artifacts")
    return {python_artifact(kind, item["url"], item["hash"], item["size"]) for kind, item in files}


def pypi_release(key: Package) -> set[PythonArtifact]:
    name, version = key
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or not re.fullmatch(r"[0-9][a-zA-Z0-9.!+_-]*", version):
        raise ValueError(f"invalid PyPI release identity {key!r}")
    metadata = registry_json(f"https://pypi.org/pypi/{name}/{quote(version, safe='')}/json")
    info = object_value(metadata["info"])
    if package(info["name"], info["version"], "PyPI") != key:
        raise ValueError(f"PyPI release identity mismatch for {key!r}")
    return {
        python_artifact(item["packagetype"], item["url"], "sha256:" + item["digests"]["sha256"], item["size"])
        for item in array(metadata["urls"]) if item["packagetype"] in ("sdist", "bdist_wheel")
    }


def pypi_artifacts(candidate: Target) -> dict[Package, set[PythonArtifact]]:
    artifacts: dict[Package, set[PythonArtifact]] = {}
    for lock in candidate.locks:
        if lock.ecosystem != "PyPI":
            continue
        for entry in tomllib.loads(lock.contents.decode())["package"]:
            if entry["source"] in ({"editable": "."}, {"virtual": "."}):
                if "sdist" in entry or "wheels" in entry:
                    raise ValueError("unexpected artifacts on a local root")
                continue
            key = package(entry["name"], entry["version"], "PyPI")
            artifacts.setdefault(key, set()).update(locked_artifacts(entry))
    return artifacts


def pypi_manifest(artifacts: dict[Package, set[PythonArtifact]]) -> list[list[Any]]:
    return [[*key, *file] for key in sorted(artifacts) for file in sorted(artifacts[key])]


def prepare_pypi(candidate: Target, inputs: Path) -> None:
    artifacts = pypi_artifacts(candidate)
    if not artifacts:
        return
    with ThreadPoolExecutor(max_workers=8) as pool:
        for key, release in zip(artifacts, pool.map(pypi_release, artifacts), strict=True):
            if not artifacts[key].issubset(release):
                raise ValueError(f"locked artifact differs from PyPI release {key!r}")
    (inputs / "pypi-registry.json").write_text(json.dumps(pypi_manifest(artifacts)), encoding="utf-8")


def require_prepared_pypi(candidate: Target, inputs: Path) -> None:
    expected = pypi_manifest(pypi_artifacts(candidate))
    if expected and (inputs / "pypi-registry.json").read_text(encoding="utf-8") != json.dumps(expected):
        raise ValueError("prepared PyPI metadata differs from the lockfiles")


def read_lock(root: Path, revision: str, name: str) -> Lock:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or "\\" in name:
        raise ValueError("lockfile path is outside the repository")
    if not git(root, "ls-tree", revision, "--", name).startswith(b"100"):
        raise ValueError("lockfile must be a regular tracked file")
    contents = git(root, "show", f"{revision}:{name}")
    ecosystem = LOCK_FORMATS[path.name]
    if ecosystem == "PyPI":
        packages, local = source_inventory(array(tomllib.loads(contents.decode())["package"]))
    else:
        packages, local = npm_sources(contents)
    if not packages:
        raise ValueError("the lockfile contains no supported registry packages")
    return Lock(name, ecosystem, contents, frozenset(packages), frozenset(local))


def target(root: Path, candidate: str | None) -> Target:
    revision, *parents = git(root, "rev-list", "--parents", "-1", "HEAD").decode().split()
    candidate = candidate if candidate is not None else revision
    if not REVISION.fullmatch(candidate):
        raise ValueError("expected a full lowercase candidate SHA")
    if candidate != revision and (len(parents) != 2 or parents[1] != candidate):
        raise ValueError("candidate does not match the checkout or prepared merge")
    names = declared_locks(root, revision)
    require_unmodified_locks(root, names)
    return Target(candidate, revision, tuple(read_lock(root, revision, name) for name in names))


def require_unmodified_locks(root: Path, names: list[str]) -> None:
    if git(root, "diff", "--name-only", "HEAD", "--", ".osv-audit.json", *names):
        raise ValueError("lockfiles or audit policy differ from the committed revision")
    files = git(root, "ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")
    if any(PurePosixPath(name).name in LOCK_FORMATS or PurePosixPath(name).name in UNSUPPORTED_LOCKS for name in files):
        raise ValueError("untracked lockfile needs to be committed before auditing")
