# Pull requests with PR Shepherd

Use the base branch's template and the project's contribution rules. If no
local template applies, use the [shared PR template](.github/PULL_REQUEST_TEMPLATE.md).
It keeps the five sections of the [Skills SDK master](https://github.com/jscraik/skills-sdk/blob/acfdca1005cf3f54ec2b18b255e765271bc9ac66/.github/PULL_REQUEST_TEMPLATE.md)
and combines related answers. Skills SDK keeps its own fields and checklist.
You can fill in either template without installing a tool.

## Writer

Keep the exact headings, field order and checkboxes. Follow the project's
approved process for creating and updating PRs, including any required helper.
Leave the number unassigned until the PR exists.

1. **Summary** — Link the issue or explain the requested outcome. Give the
   acceptance criteria and say what's outside scope.
2. **Impact and risk** — Identify affected callers and explain how to recover.
3. **Evidence** — Link proof under **Before** and **After**. Record each
   validator as a **Command**. Explain gaps under **Untested or blocked paths
   and why**. Under **AI assistance**, name the tool, what it did and what
   people reviewed or still need to review. Otherwise write “No AI assistance.”
   Leave out prompts and session logs.
4. **Reviewer focus** — Point to the decision that needs review and how to check it.
5. **Readiness** — Give separate creation and update results on one line.
   Record any required helper's result. Link open threads, name each owner
   and say what would close each thread. If none remain, say what you checked.
   For pending checks, give the current status and next step.

## Completing the description

Keep each answer on its field's line. Give full commit IDs for **Base SHA**
and **Head SHA**. Under **Tested SHA and environment**, put the full tested
ID first, then the environment. If you tested a different commit from the
head, append `Gap: <reason>` on that line.

Repeat **Command** for each run, with the environment, scope and result.
For example, ``- Command: `python3 scripts/verify-community.py` → pass; Linux, Python 3.11.9, PyYAML 6.0.1; shared PR template, forms, labels and issue chooser``.
For `blocked` or `not run`, give the reason after the result.
Remove private paths, receipts and sensitive output.

The evidence job uses the base commit's template. Older descriptions need
the full head ID under **Evidence**, a validation result and a completed
declaration. Current checks also verify base and head IDs, tested revision,
environment, command outcomes and checklist wording. Drafts can fail until
the evidence is complete. Refresh affected checks and AI disclosure after
each push.

The checklist job also reads comments. It excludes optional CodeRabbit
controls for unit tests, simplification, documentation and Autofix.
Leave ordinary review tasks unchecked until verified.

## Review

Check the original acceptance criteria, verify the evidence and confirm
all required checks passed. Record what failed or couldn't run and how
much it covered. Link current evidence reviewers can access. A local schema
check can confirm fields exist. Rendering and routing need a GitHub preview
or a real submission. Keep unverified findings open and say what proof is missing.

## Green Sweep

Check the current head, base-dependent checks, external CI, project validators,
automated reviews, human approvals and all threads. A requested review is
pending. Local feedback can't satisfy a hosted review requirement. After a
commit changes, keep earlier observations as history and refresh affected proof.

Keep PR Shepherd's evidence record private and tied to one PR. Its JSON checker
only verifies consistency. Record mergeability and blockers separately from
permission to merge. A completed checklist neither proves success nor grants approval.

## Adopting the shared default

Check `.github`, the root and `docs` for overrides. Keep local fields, review
thresholds and required receipts. Map them to the five sections and update
dependent checks together. Compare with
`python3 scripts/verify-community.py --template path/to/local-template.md`.

If there's no local template, check the account default branch and preview
an unsubmitted PR before claiming inheritance. Treat the entire local issue
template directory as one override. Keep the previous file and revision.
To recover, revert the change in its own repository and recheck the form.

## Testing the shared defaults

With Python 3.11+ and PyYAML 6, run `python3 scripts/verify-community.py`
and `python3 -B -m unittest discover -s scripts`. Keep all seven shared checklist
items unchanged and in order. Local extensions may add items while retaining
the applicable SDK or shared checklist.
