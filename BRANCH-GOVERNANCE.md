# Personal branch governance

Use this guide for repositories owned by jscraik. For company discovery or
individually enrolled college projects, use [Organisation governance](ORGANIZATION-GOVERNANCE.md).
For project workflows, see [Workflows and labels](WORKFLOWS-AND-LABELS.md).

## Check default branch controls

Run local commands from this repository's root with Python 3.11 or later.
For live reports, use the owner's authenticated GitHub CLI session.
Start with a read-only inventory.

```sh
python3 -B scripts/governance.py
```

Without a publisher ID, the [checker](scripts/governance.py) reports branch
controls and returns `unknown` (exit 2). To check the three required checks
against their publisher, replace `ID` with the reviewed GitHub App's numeric
ID. The second command renders the proposed ruleset offline. Neither command
changes settings.

```sh
python3 -B scripts/governance.py --app-id ID
python3 -B scripts/governance.py --app-id ID --plan
```

| Exit | Meaning |
| --- | --- |
| 0 | The requested configuration was observed or the offline plan rendered. |
| 1 | The audit found drift. Use `--details` in a private terminal to locate missing protections. |
| 2 | Evidence is incomplete or input is invalid. Check the publisher ID, access and inventory. |

The audit includes active private and newly created repositories. Investigate
visibility if fewer than 23 active or nine private projects appear. These
minimums cannot detect every change in token scope. GitHub Actions reports
aggregate counts for this audit. Keep local `--details` output private.

## Prepare a private pilot

The [Shared branch governance workflow](.github/workflows/governance.yml)
publishes `governance/ci`, `governance/review` and `governance/labels`.
Scheduled publishing can start once `GOVERNANCE_APP_ID` is set. Keep
`GOVERNANCE_ROLLOUT` unset during the pilot.

Restrict the two Actions environments to the `main` branch before adding secrets.
Install a private GitHub App on all repositories with Checks write, Contents
and Pull requests read, and webhooks off. Save its PEM as
`GOVERNANCE_PRIVATE_KEY` in `governance-publisher`. In `governance-admin`,
save a fine-grained `GOVERNANCE_ADMIN_TOKEN` with Administration write and
Pull requests read, restricted to the private pilot first.

Configure [label sync access](WORKFLOWS-AND-LABELS.md#check-the-shared-label-catalogue)
for `LABEL_SYNC_TOKEN` before publishing. The publisher uses it to update PR labels.

### Set the repository variables

| Variable | Value |
| --- | --- |
| `GOVERNANCE_CLIENT_ID` | The publisher App's client ID. |
| `GOVERNANCE_PILOT_ID` | The private pilot's numeric repository ID. |
| `GOVERNANCE_CI_PROFILES` | A JSON object mapping repository IDs to trusted check names and issuers. |
| `GOVERNANCE_APP_ID` | The publisher App's numeric ID. Set this last. |

**Give the pilot its own profile.** Both the [publisher](scripts/publish_governance.py)
and [rules job](scripts/reconcile_governance.py) require its exact repository ID.
A wildcard (`"*"`) can supply a verified common profile for other repositories.
It cannot replace the pilot entry.

For example, if the pilot is repository `123` and the trusted App that
publishes its `tests` check has ID `15368`, use `{"123":{"tests":15368}}`.
Confirm the actual PR check names and issuers before adding any project.

For CircleCI commit statuses, grant the App **Commit statuses** read access
and approve the installation update. Use the exact context and bot login,
for example `{"123":{"ci/circleci: tests":"circleci-app[bot]"}}`.
The publisher checks the latest status for the PR commit against the bot's
numeric identity. A pending rerun, an unavailable status token or a different
sender blocks that CI check. A mixed profile requires every source to pass.

## Activate shared branch governance

First complete [Prepare a private pilot](#prepare-a-private-pilot), including
the repository variables and the pilot's CI profile. Set `GOVERNANCE_APP_ID`
only after the rest of the pilot setup is complete.

Run **Shared branch governance** on `main`. Publishing can update checks
and [PR labels](WORKFLOWS-AND-LABELS.md#pr-classification). The `apply` mode
can create missing rulesets. Stop if the pilot or its evidence is unverified.

1. Run `publish`. Check a non-draft PR from the same repository.
   Require successful CI and clean Codex and CodeRabbit
   summaries for its head. Push again and verify the old evidence cannot pass.
2. Once CI, review and labels pass again, run `apply`, then `verify`. Apply creates
   missing rules only with fresh PR proof. Verify reads saved and effective
   rules. Existing protections stay in place. Close the test PR without merging.
3. After pilot verification, extend admin access and set `GOVERNANCE_ROLLOUT`
   to `enabled`. The 15-minute schedule discovers active projects including new
   repositories. A project without a qualifying PR stays pending. Check the
   verified count and run the [audit](#check-default-branch-controls) before claiming full coverage.

## Roll back enforcement

Before disabling rollout, identify every branch that still requires the
shared checks. Disabling `GOVERNANCE_ROLLOUT` stops scheduled rule changes
and limits [publishing](scripts/publish_governance.py) to the pilot. Other
repositories can be left waiting for checks. Arrange continued coverage
for those branches before proceeding.

Disable rollout, then remove only the verified shared ruleset where
necessary. Check the effective rules again. Keep publishing until no branch
depends on the checks.

## Diagnose rollout results

The publisher reports unmapped projects and withdraws any existing shared CI
pass on open default-branch PRs when a profile disappears. The rules
job still fails until every active project verifies. During rollout, check
the profile, current publisher proof and effective branch rules separately.

- If initial discovery fails or the pilot has no explicit profile, the job
  stops before logging repository outcomes.
- If pilot verification fails during expansion, only the pilot is reported.
- After pilot verification, the rules job logs one outcome per repository ID.
  Only public repositories include a branch name. If the final inventory
  check fails, those outcomes have already been logged.

| Reason | Meaning |
| --- | --- |
| `effective_rules_match` | Saved and effective rules match the baseline. |
| `ci_profile_missing` | No CI profile maps to the repository. |
| `missing_current_publisher_proof` | No open PR carries current publisher proof. |
| `managed_ruleset_missing` | Verify mode found no managed ruleset and did not create one. |
| `configured_rules_mismatch`, `effective_branch_rules_mismatch`, `ruleset_*_mismatch` | A saved ruleset, or the rules applying to the branch, differ from the baseline. |
| `api_or_evidence_unavailable` | A GitHub API call or evidence check failed, so the repository is unverified. In apply mode the ruleset may already have been created before a later step failed. |

Other reasons name a repository, pull-request or merge-method precondition.

## Inspect a named branch

Replace `OWNER/REPO` and `BRANCH` with the repository and branch to inspect.
This command neither publishes checks nor changes settings.

```sh
python3 -B scripts/verify_governance_branch.py OWNER/REPO BRANCH
```

Use an authenticated GitHub CLI session. The report shows the observed branch
tip, whether GitHub marks the branch protected, and required check names and
source App IDs from active rulesets. Classic branch protection check names and
whether the checks passed on a PR are not included, and the report records
`"classic_protection": "not_inspected"`. An empty check list is not proof that
nothing is required. Keep the report private.

## Replay review coverage locally

Run `python3 -B scripts/governance.py --review-snapshot scripts/historical-review-audit.json`
from the checkout. This local report never requests reviews, publishes checks,
changes rules or decides merge eligibility. A successful exit means the report
ran. Existing publisher and ruleset behaviour stays in effect.

The [seven PRs](scripts/historical-review-audit.json) replay public observations
with both providers selected for the pilot. This selection does not describe
a GitHub approval requirement. The [isolated cases](scripts/historical-review-cases.json) retain selected public
comment fields and markers at the recorded PR heads. Each isolates one
provider. On #135 a skip supersedes earlier CodeRabbit coverage. On #136
Codex failed on a different commit. On #130 Codex completed code review
with unresolved findings. Their severity needs separate assessment.

Replay the [later heads](scripts/historical-review-new-heads.json) with
`python3 -B scripts/governance.py --review-snapshot scripts/historical-review-new-heads.json`.
These snapshots preserve the 20 December 2026 observations at 17:26 UTC.
On #141 a fresh comment review counted despite an open thread. On #142
CodeRabbit skipped the new head, so its previous review no longer counted.
A provider can update the same comment or check again on the same commit.

For another replay, supply a JSON array from a trusted collector. Use one
record per repository, target branch, PR and full head SHA. Local files
cannot authenticate themselves. Refresh all observations after a push.

- List each required provider once in `required_reviews` using `codex` and
  `coderabbit`. Duplicate names leave coverage unresolved.
  Supply GitHub issue comment IDs, browser URLs, bot user
  objects and bodies in `comments`. Include all relevant attempts.
  Supplementary receipts and quota notices cannot establish completion.
  Conflicting summaries stay unresolved. Only code review counts here.
- When supplying `rabbit_checks`, include only the latest authoritative
  CodeRabbit run on the current head with numeric App ID in `app`,
  `head_sha`, `status`, `conclusion` and `title`. Multiple runs leave
  coverage unresolved. A pause overrides retained coverage even after
  a successful check. Skipped, failed and pending runs prevent coverage.
  Success alone cannot establish it.
  CodeRabbit needs a structured reviewed marker matching the full head
  and either a matching range or an authenticated `COMMENTED` submission
  on that commit. For a textual range, record the full PR base SHA from
  GitHub in `base` at collection time. Both endpoints must match `base`
  and `head`. Include the submission ID, browser URL, user, body,
  state and commit ID in `reviews`, oldest first. For submission evidence,
  supply a successful run. If supplying run times, include both `started_at`
  and `completed_at` and each submission's `submitted_at` with time zones.
  The report validates all matching submissions within the supplied window
  and cites the last one. Set `review_inventory_head` only after
  checking all review pages for that head. Without a verified maintainer
  assessment, a human approval remains unverified. An inventory without
  current human approvals reports `none`.
- Supply the complete review thread counts as `threads` with `head`,
  `open` and `total`. Open conversations
  block clearance. Missing or inconsistent counts cannot establish clearance.
  A request for changes survives a push until dismissed or superseded by an
  approval from the same numeric reviewer ID on the current head. This does
  not verify maintainer authority. Zero open threads alone cannot establish clearance.
  A current unresolved provider flag leaves clearance unverified even
  when the provider completed review. Stale flags do not clear findings.
- Supply the effective named formal approval requirements for that branch
  in `required_approvers` as an array of logins. A named findings-only bot
  produces an incompatible rule. An empty list means no named requirements.
  Omit the field when unknown. A generic approval count cannot identify a bot.
- Supply independently verified `ci` (passed, pending, failed),
  `blocking_findings` (open, clear) and `maintainer_approval` (approved,
  pending, declined) records, each with `head` and `status`. Only use
  approval from a verified human maintainer with `actor_type` set to `User`
  and `verified_maintainer` set to true. Missing records remain unknown.
  The replay does not fetch effective rules or infer any of these results.
