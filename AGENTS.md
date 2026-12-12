# Maintaining the shared GitHub defaults

Read [the contribution guide](CONTRIBUTING.md) and [the shared PR template](.github/PULL_REQUEST_TEMPLATE.md).
For changes to a template, review [the PR Shepherd contract](PR-SHEPHERD.md).
For support and private reporting, follow [Support](SUPPORT.md) and [Security](SECURITY.md).

Keep changes on a dedicated branch. Read the target repository's own instructions
and template before preparing any downstream change. Keep each project's licence,
review requirements and command owners intact. Do not assume that files served
by GitHub are present in a checkout.

For an AI-assisted PR in this repository, retain a safe task description and
session summary under [ai/](ai/README.md). Reference both under Evidence.
Do not publish raw chats, private receipts or personal workstation paths.

Stop before publishing an AI-assisted change if either record cannot be
committed safely. Follow [the AI record guide](ai/README.md) for names and
required fields. Record human review separately from automated checks.

<!-- AGENT-FIRST-SCAFFOLD:START -->
## Verification

From the repository root, use Python 3.11+ with PyYAML 6. Run
`python3 scripts/verify-community.py` and `git diff --check`. For template
changes also run `python3 -B -m unittest discover -s scripts`. Review the
rendered forms before rollout. Report local and hosted results separately.

### Maintainer checks

For configured maintainers, the verification wrapper is required.
Run the following Bash block from inside the checkout you
are reviewing. `CODEX_POLICY_SOURCE` must point to the trusted, configured
policy directory containing `scripts/`.

```bash
(
  set -eu
  repo_root="$(git rev-parse --show-toplevel)"
  : "${CODEX_POLICY_SOURCE:?Set CODEX_POLICY_SOURCE to the configured policy directory}"
  bash "$CODEX_POLICY_SOURCE/scripts/verify-work.sh" --repo-root "$repo_root"
)
```

Confirm the wrapper reports the intended repository root. If the tools are
missing, the checkout is unsupported or the reported root differs, record
the affected check as blocked. Do not install personal tools or count a
different repository's results. Keep new PRs in draft for handoff when a
required check is blocked.

Use the base branch's PR template and report commands, outcomes and limitations.
<!-- AGENT-FIRST-SCAFFOLD:END -->
