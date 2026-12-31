# Maintaining the shared GitHub defaults

Read [Contributing](CONTRIBUTING.md) and the [shared PR template](.github/PULL_REQUEST_TEMPLATE.md).
For template changes, read [PR Shepherd](PR-SHEPHERD.md). For help or private
reports, follow [Support](SUPPORT.md) and [Security](SECURITY.md).
For dependency audit changes, follow the [shared OSV audit contract](OSV-AUDIT.md).

Use a dedicated branch. Before changing another repository, read its instructions
and template. Preserve its licence, review requirements and command owners.
Files shown on GitHub may be absent from the checkout.

Follow [PR Shepherd](PR-SHEPHERD.md#writer). Record AI assistance and validation
under **Evidence** in the PR. Never commit prompts or session logs. Omit private
receipts, raw transcripts and personal paths from the description.

<!-- AGENT-FIRST-SCAFFOLD:START -->
## Verification

From the repository root, use Python 3.11+ with PyYAML 6. Run
`python3 scripts/verify-community.py` and `git diff --check`. Review the
rendered forms before rollout. Report local and hosted results separately.

Run the offline suite with `python3 -B -m unittest discover -s scripts`
for template, governance, evidence or workflow changes. Keep required checks visible
and report blocked checks in the draft handoff.

Use the base branch's PR template and report commands, outcomes and limitations.
<!-- AGENT-FIRST-SCAFFOLD:END -->
