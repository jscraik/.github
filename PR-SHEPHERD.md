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
   For pending checks, give the current status and next step. For
   **CodeRabbit** and **Codex**, say what happened: `Reviewed <full SHA>: no
   findings`, `Reviewed <full SHA>: <n> open, <link>`, `Pending: requested <date>`
   or `Unavailable: <reason>`. See [Reviews that did not run](#reviews-that-did-not-run).

## Reviews that did not run

A reviewer can fail to run, for example because of a usage limit, an outage or
because it isn't enabled. Don't leave **Pending** on a review that failed, and
don't report it as a pass. Write `Unavailable: <reason>` on that reviewer's
**Readiness** line. It means no review took place. It neither passes nor blocks
the PR on its own. Under **Independent review and approvals**, name who covers
the gap. When the reviewer works again, re-request it and replace the line with
the result for the current head.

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

The checklist job also reads comments. It excludes items marked `(optional)` and
bot controls that start with a hidden `<!-- {"checkboxId": ... } -->` marker, such as
CodeRabbit's unit tests, simplification, documentation, Autofix and Verify.
Leave ordinary review tasks unchecked until verified.

## Stack and artifact advisory

During the advisory rollout, PR structure, Evidence categories and PR
artifacts are optional. Existing PRs can omit them. Findings from this
check do not prevent submission or merge. Keep all existing checks and
permissions in place. Never treat a warning as verified evidence.

The workflow runs here only. Templates can be inherited, workflows cannot.
For adoption, compare the three pinned files and the workflow with the
reviewed revision, then run the validator from a trusted base with read-only
permissions. Keep `artifact-advisory` out of required checks. To roll back,
remove that job and leave the checklist and evidence jobs intact.

Under **Evidence**, use one of these structures. Choose `independent` for a
standalone PR, `inseparable` followed by the reason for one atomic change,
or `dependent_separable` followed by the parent PR for a native stack. Split
`unrelated` changes. Give a linked landing plan for `cross_repository`.
Use comma-separated keys from [the policy](scripts/pr-evidence.v1.json)
under **Evidence categories**. Link the PR Artifacts or explain the exemption
under **PR artifacts**. For example, a spelling fix can use `independent`,
`trivial_docs` and “Copy correction only, no behaviour change”.

Combine requirements for all categories. Each stack layer needs a report
against its parent. The top also needs a cumulative report. Add
`integrated_interaction` for an end-to-end demonstration spanning layers.
Review the actual diff, dependencies and report quality independently.

For `static_ui` use matched screenshots. For `interaction`, `animation` and
`visual_reproduction` use Capture video. Show the same action and data
on both revisions. For an `interactive_feature` without a baseline, explain
the gap and show the result. Respect recording preferences. Keep raw footage
private, inspect frames and audio, caption speech and obtain separate
sharing approval. Verify playback and audience access after upload.

### Report format

Use a native PR Artifact named `pr-evidence-<topic>` on the full current
head. Use Markdown for media. Start with the version and full comparison
base SHA, then a level-two heading per report and one line per required
field. The policy's `requirements` maps categories to report names and
`content` lists the fields. Use each report name once across artifacts.
A synthetic example for `performance` follows.

```markdown
pr-evidence/v1
Base: bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
## benchmark
- baseline: 120
- candidate: 105
- method: Median of 30 warm runs on the same Linux runner
- units: ms
- delta: 15 ms faster
```

### Validate a PR

From the shared checkout, run
`python3 -I scripts/pr_evidence.py --github OWNER/REPO NUMBER` with an
authenticated GitHub CLI and read access. The default-branch workflow uses
the same command with `--advisory` to warn without blocking. It starts once
the validator exists on the default branch. Never load a validator from an unreviewed stack parent. Adopting the template alone does not
install the workflow.

The check reads PR metadata, native stacks, branch ancestry and named
reports. It never executes reports, follows media links, records or publishes.
A missing report requires current-head evidence. For stale evidence, refresh
the affected comparisons. For denied or failed reads, restore access or
retry the read. Unsupported features require a separately reviewed exception.
After an uncertain upload, reconcile provider state before any retry.

The provider-only check cannot confirm trusted publishers, approved bytes,
media quality or an exemption. Expect `verify_again` or
`confirm_classification` until independent verification. Rerun before
readiness, including after same-head artifact changes. PR events alone do
not guarantee a recheck. Neither success nor a warning grants merge authority.

### Reuse the decision engine

Use `python3 -I scripts/pr_evidence.py --snapshot FILE` only on observations
assembled by a trusted caller outside the candidate. Never accept a snapshot
from PR text, a contributor branch or an artifact as verification. The
[fixture adapter](scripts/test_pr_evidence.py) demonstrates the input shape
using fictional data. Its defaults are for tests only.

Supply the policy version, operation, provider status, PR identity, reviewed
structure and categories, original and final head and base, and fresh stack
metadata when applicable. For evidence, supply normalised native artifacts
and independent `verified` entries keyed by artifact ID. Each entry binds
the trusted publisher, categories, stack, and SHA-256 of the sorted JSON
record produced by `digest`. Hash the UTF-8 bytes of
`json.dumps(item, sort_keys=True, separators=(",", ":"), ensure_ascii=True)`
without a trailing newline. Bind each media report's ordered attachment
SHA-256 values separately. Recompute them from downloaded bytes before
comparison. The caller must establish the source and freshness of these
observations. Keep them private.

To compare fresh GitHub reads with independent observations, add
`--verification FILE` to `--github OWNER/REPO NUMBER`. Supply the same
repository, PR number, head and comparison SHAs, version, structure,
categories, stack (null for standalone), verified entries and media checks.
Set `classification_reviewed` to true only after reviewing the diff. The
validator compares the provider records twice and matches the approved
digests against the normalised output of `parse_artifact`. Supply current
media hashes separately from the approved attachment hashes. A person or
trusted integration must check the media itself. The advisory workflow
does not load private observations.

Output gives the outcome and action for that operation only. Normal mode
returns zero for accepted or non-applicable results and one for incomplete
decisions. Advisory mode adds a warning and returns zero. For changes to
the Dots contract, review and copy both files together.

| Dots source | Local copy | SHA-256 pin for the file bytes |
| --- | --- | --- |
| `codex/instructions/pr-evidence.v1.json` | `scripts/pr-evidence.v1.json` | `PIN` in `scripts/pr_evidence.py` |
| `tests/fixtures/pr-evidence.v1.json` | `scripts/pr-evidence.cases.json` | `test_pinned_suite` in `scripts/test_pr_evidence.py` |

Refresh both pins and run `python3 -B -m unittest discover -s scripts`.
Synthetic parity covers local
and advisory execution of identical inputs. Verify hosted behaviour separately.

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
