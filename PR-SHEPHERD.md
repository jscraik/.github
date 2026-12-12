# Pull requests with PR Shepherd

Use the [shared PR template](.github/PULL_REQUEST_TEMPLATE.md) where no local
template applies. Its five sections and fields come from the
[Skills SDK master](https://github.com/jscraik/skills-sdk/blob/acfdca1005cf3f54ec2b18b255e765271bc9ac66/.github/PULL_REQUEST_TEMPLATE.md).
The account default keeps the seven checklist purposes and makes branch names,
unaffected contracts, the guarded update helper and cleanup portable. Skills SDK
retains its stricter wording. No tool installation is needed to fill the template.

## Writer

Read the effective template and the target's contribution rules. Use its exact
headings, field order and checkboxes. Include an issue or explain the requested
outcome. Separate scope, effects on callers and recovery. Report the base,
head and tested revisions. Before a PR exists, leave the number unassigned.
Before a check runs, record its actual state and the missing step. Use the
approved creation and update route. A helper requirement cannot be waived by
using the account default.

Keep the disclosure in the PR description under **Evidence**. Use the
**AI assistance** field to identify the tool, its contribution and what a
person reviewed or still needs to review. If no AI was used, write “No AI
assistance.” Keep exact commands, results and limitations in their evidence
fields. Update both the disclosure and the checks when the work changes.
This repository requires no separate prompt or session files.

## Review

Compare the change against the original acceptance criteria. For each command
record the actual invocation, result, environment and coverage. For example,
a successful local schema check proves the expected fields exist. A GitHub
preview or a real submission is needed to demonstrate rendering or routing.
Record the full scope of a failed or unavailable check. Link accessible,
current evidence. Keep unverified findings open with the next proof needed.

## Green Sweep

Refresh the exact head, base-sensitive checks, required external CI, project
validators, automated reviews, human approvals and thread inventory. A requested
review is pending. A local review cannot satisfy a hosted requirement. When
a commit changes, retain previous observations as history and refresh affected
proof. Record mergeability and blockers separately from permission to merge.

PR Shepherd's evidence record is private working context for an identified PR.
Its JSON checker validates the consistency of that record. Markdown and checked
boxes do not grant authority or certify a passing candidate.

## Adopting the shared default

Check .github, the root and docs for local overrides. Keep any local fields,
review thresholds and receipts required by project automation. Map them into
the five sections and update dependent checks in the same change. Compare with
`python3 scripts/verify-community.py --template path/to/local-template.md`.
For a project with no local template, verify the shared template on the account
default branch and preview an unsubmitted PR before claiming hosted inheritance.
For issues, review the entire local issue-template directory as one override.
Keep the previous file and revision for recovery. Revert an affected change
in its owning repository and recheck the corresponding form.

## Testing the shared defaults

Run `python3 scripts/verify-community.py` and
`python3 -B -m unittest discover -s scripts` with Python 3.11+ and PyYAML 6.
The shared template must keep its seven exact checklist items in order.
A local extension may add items while retaining the SDK or shared checklist.

## Completing the description

Use the template on the base branch. Keep each field's answer on the same line.
Use full commit IDs for Base SHA and Head SHA. Give the full tested commit ID
followed by the environment. If it differs from the head, add
`Gap: <reason>` after the environment on the same line. For example,
``- Command: `python3 scripts/verify-community.py` → pass`` records one run.
Repeat the Command field for other runs. For a blocked or unrun command,
give the reason after the outcome. Remove private paths and sensitive output.

The evidence job checks the event description against the base template.
The earlier form needs the full head commit under Evidence, a validation result
and a completed declaration. The new form also checks base and head identity,
tested revision and environment, command outcomes and checklist wording.
Drafts can fail until the evidence is ready. After a push, update the description
to match the new revision. Reviewers must confirm the evidence is true and
all required checks passed. Completing the form never grants merge authority.

The checklist job also reads comments. The optional CodeRabbit task controls
for unit tests, simplification, documentation and Autofix are excluded.
Leave ordinary unresolved review tasks unchecked until verified.
