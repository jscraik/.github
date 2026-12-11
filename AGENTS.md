# Maintaining the shared GitHub defaults

Read [the contribution guide](CONTRIBUTING.md) and [the shared PR template](.github/pull_request_template.md).
For changes to a template, review [the PR Shepherd contract](PR-SHEPHERD.md).
For support and private reporting, follow [Support](SUPPORT.md) and [Security](SECURITY.md).

Keep changes on a dedicated branch. Read the target repository's own instructions
and template before preparing any downstream change. Keep each project's licence,
review requirements and command owners intact. Do not assume that files served
by GitHub are present in a checkout.

Maintain [the task graph](.agent/PLANS.md) for significant changes. Run
`python3 scripts/verify-community.py` from this checkout with Python 3.11+
and PyYAML 6. Run `git diff --check` and review the rendered forms before rollout.
Report unavailable checks explicitly. Never treat a local check as a hosted result.

For an AI-assisted PR in this repository, retain a safe task description and
session summary under [ai/](ai/README.md). Reference both under Evidence.
Do not publish raw chats, private receipts or personal workstation paths.

<!-- AGENT-FIRST-SCAFFOLD:START -->
## Agent-First Scaffold Contract (managed by ~/.codex)

This repository participates in Jamie's global agent-first scaffold program.

Required global references:
- `$HOME/.codex/instructions/openai-agent-workflow-playbook.md`
- `$HOME/.codex/instructions/README.checklist.md`
- `$HOME/.codex/instructions/validator-contracts.md`
- `$HOME/.codex/instructions/strict-toggle-governance.md`
- `$HOME/.codex/instructions/agent-first-scaffold-spec.md`

Repo-level requirements:
- Maintain `.agent/PLANS.md` using `tasks / id / depends_on` contract.
- Validate plan files with:
  `python3 $HOME/.codex/scripts/plan-graph-lint.py <plan-file>`
- Run canonical verification:
  `$HOME/.codex/scripts/verify-work.sh`

State model: `S0 -> S1 -> S2 -> S3 -> S4 -> S5` with rollback to `Sx` on critical governance events.
<!-- AGENT-FIRST-SCAFFOLD:END -->
