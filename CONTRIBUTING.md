# Contributing Guide

Thanks for contributing! This guide explains how to report issues, propose changes, and get a PR merged.

## Quick links

Use the project's own policies first. If it has no local policy for a topic,
use the corresponding account default.

- [Code of conduct](https://github.com/jscraik/.github/blob/main/CODE_OF_CONDUCT.md)
- [Security and private reporting](https://github.com/jscraik/.github/blob/main/SECURITY.md)
- [Support](https://github.com/jscraik/.github/blob/main/SUPPORT.md)
- [Accessibility](https://github.com/jscraik/.github/blob/main/ACCESSIBILITY.md)

## Ground rules

- Be respectful and constructive (see Code of Conduct).
- Keep PRs small and reviewable when possible.
- Prefer discussing non-trivial changes before implementing them.

## What counts as a good contribution

- Bug fixes, improvements, refactors that reduce complexity
- Documentation improvements (including examples and troubleshooting)
- Tests and CI reliability improvements
- Performance improvements with evidence (benchmarks/profiling)
- Issue triage: reproductions, minimal examples, labeling suggestions

## Before you open an issue

1. Search existing issues/discussions (including closed).
2. Confirm you're on a supported version.
3. Collect minimal reproduction steps (or a small repo/snippet if feasible).

**Do not file security vulnerabilities publicly.** Use the project’s private reporting route or the security link above.

## Before you open a pull request

### 1) Align on approach

For anything beyond small fixes:

- Open an issue or discussion first (or comment on an existing one).
- Explain the problem, constraints, and proposed approach.

### 2) Development setup

Each repository may have repo-specific setup steps in its README. In general:

- Fork the repository (or use a branch if you have access)
- Create a feature branch from the default branch
- Run formatting, lint, and tests locally before pushing

Use the target project's documented commands and maintained wrappers. Record
what actually ran and explain blocked checks. For changes to the shared defaults
run `python3 scripts/verify-community.py` in the .github repository.

## Pull requests

Use a Conventional Commits title and the target's effective template. Follow the
[shared PR Shepherd guide](https://github.com/jscraik/.github/blob/main/PR-SHEPHERD.md)
when the project uses the shared default. Include behaviour evidence, recovery,
current revision, reviewer focus and unresolved checks. Keep unrelated changes
separate. Update tests and documentation for changed behaviour.

## Code style & quality

- Prefer clarity over cleverness.
- Keep public API changes explicit; document migrations for breaking changes.
- Add logging/telemetry only where appropriate and avoid sensitive data.

## Reviews

- Maintainers may request changes, re-scoping, or splitting PRs.
- If you disagree with feedback, explain tradeoffs and propose alternatives.

## Licensing

By contributing, you agree that your contributions are licensed under the repository's existing license.

## Contributor attribution

We appreciate attribution in release notes and changelogs where applicable.
