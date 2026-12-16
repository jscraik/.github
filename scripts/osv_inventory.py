"""Read the dependency inventory of supported lockfiles."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit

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


def npm_inventory(contents: bytes) -> set[Package]:
    data = object_value(json.loads(contents))
    if data["lockfileVersion"] not in (2, 3):
        raise ValueError("expected npm lockfile version 2 or 3")
    entries = object_value(data["packages"])
    return {npm_package(location, object_value(entry)) for location, entry in entries.items() if location}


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
        packages, local = npm_inventory(contents), set()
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
