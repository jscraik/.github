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

Stop before publishing an AI-assisted change if either record cannot be
committed safely. Follow [the AI record guide](ai/README.md) for names and
required fields. Record human review separately from automated checks.

For configured maintainers, keep the plan and verification gates required.
Use the configured tool directory for `plan-graph-lint.py .agent/PLANS.md` and
`verify-work.sh`. Do not install personal tools just to submit a change.

Run `python3 -B -m unittest discover -s scripts` for template changes.
Use the base branch's PR template for the description. A local check cannot
replace required maintainer verification. When additional maintainer checks
apply, report missing tools as blocked and leave the PR in draft for handoff.
