# Pull requests with PR Shepherd

Use the [shared PR template](.github/pull_request_template.md) where no local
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
The checker looks for blank template fields, heading order and at least seven
unchecked readiness items. It does not validate completed PR bodies, compare
checklist wording or prove that a project enforces these requirements.
