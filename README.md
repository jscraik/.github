# Shared GitHub community files

Start with the project's README and local policies. This public repository
provides defaults for [jscraik](https://github.com/jscraik)'s public and private repositories.

- **Need help or can't use a form?** See [Support](SUPPORT.md) or email <jscraik@brainwav.io>.
- **Found a bug or have a feature request?** Open an issue in the affected project.
- **Suspect a security problem?** Report it privately using the project's policy
  or the [shared security policy](SECURITY.md). Keep details out of public issues.

## Shared policies and templates

| Purpose | Files |
| --- | --- |
| Community | [Accessibility](ACCESSIBILITY.md), [Code of conduct](CODE_OF_CONDUCT.md), [Contributing](CONTRIBUTING.md), [Security](SECURITY.md), [Support](SUPPORT.md) |
| Issues | [Chooser](.github/ISSUE_TEMPLATE/config.yml), [Bug report](.github/ISSUE_TEMPLATE/01-bug-report.yml), [Feature request](.github/ISSUE_TEMPLATE/02-feature-request.yml), [Documentation](.github/ISSUE_TEMPLATE/03-documentation.yml), [Internal task](.github/ISSUE_TEMPLATE/04-task.yml) |
| Pull requests | [Shared PR template](.github/PULL_REQUEST_TEMPLATE.md) |
| Discussions | [Q&A](.github/DISCUSSION_TEMPLATE/q-a.yml), [Ideas](.github/DISCUSSION_TEMPLATE/ideas.yml), [Announcements](.github/DISCUSSION_TEMPLATE/announcements.yml), [Show and tell](.github/DISCUSSION_TEMPLATE/show-and-tell.yml) |
| Sponsorship | [Funding configuration](.github/FUNDING.yml) |

## How GitHub chooses a default

GitHub checks the project first, then this repository. For files with several
possible locations, it looks in `.github/`, the root and `docs/`, in that order.
Some files have a fixed location. See [GitHub's default community file rules](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file).

- **Issues** — One valid local form or a local `.github/ISSUE_TEMPLATE/config.yml`
  replaces the **entire shared issue chooser**. Check all forms and labels together.
- **Discussions** — Enable Discussions in the project. Match the filenames
  in `.github/DISCUSSION_TEMPLATE/` to its category slugs.
- **Funding** — Use `.github/FUNDING.yml`.
- **Security** — Each project controls private reporting. We use GitHub's
  built-in form. A [custom reporting form](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository)
  can change which fields API callers must supply.

Inherited files appear on GitHub but stay out of the project's history,
clones, packages and downloads. Keep the licence, [agent instructions](AGENTS.md),
setup commands and review requirements local. Adopt [Governance](GOVERNANCE.md)
explicitly if it applies.

## Before removing a duplicate

**Codestyle still requires local copies** of `CODE_OF_CONDUCT.md`,
`CONTRIBUTING.md` and `SECURITY.md`. Accepting verified defaults is still a
proposal. Keep those files while the checks apply.

1. Compare the default branch's contacts, conduct enforcement, supported
   versions and contribution steps with these defaults. Preserve local
   commitments and stricter automation.
2. Check links, builds, offline docs and distribution needs. Keep files readers
   or tools depend on. Otherwise use the shared URL and record the reviewed
   revision and old path in the PR.
3. Propose removal in the owning project. Run its checks and preview the
   forms without submitting. Local overrides can hide defaults until merge.
4. After merge, check live policy links, the issue chooser or a new PR
   description. If anything's missing, revert the removal and check again.

## Pull request evidence

Follow [PR Shepherd](PR-SHEPHERD.md). Keep the five sections and seven checklist
items in order. Under **Evidence**, give full base, head and tested commit IDs,
environment, exact commands, results and limits. Explain any revision gap.
Name the AI tool, its contribution and outstanding human review, or say no AI
was used. Omit chat IDs, transcripts and private receipts.

The [checklist workflow](.github/workflows/require-checklist.yml) runs two jobs.

- **Evidence** uses the base commit's checker and template to check the
  description, revisions, command results and completed checklist. Refresh
  evidence after each push. Reviewers still need to verify the claims.
- **Checklist** also reads comments. It excludes optional tasks and recognised
  CodeRabbit controls. Finish each task before ticking it.

Drafts can fail while evidence is incomplete. Passing both jobs doesn't
authorise a merge.

## Automation requires separate adoption

Configure workflows and labels in each project. GitHub doesn't install them
automatically. Set up [PR titles](.github/workflows/pr-title.yml), checklist
enforcement and [PR labelling](.github/workflows/pr-labeler.yml) with local
[path rules](.github/labeler.yml). Verify a real run before requiring a check.
GitHub also supports [organisation workflow templates](https://docs.github.com/en/actions/how-tos/reuse-automations/create-workflow-templates).

[Label sync](.github/workflows/label-sync.yml) runs daily, on manual dispatch
and after changes to the [manifest](.github/labels.yml) or sync code on `main`.
It covers enabled, unarchived repositories owned by jscraik, including private
projects and excluding forks. It creates or updates shared labels by name,
preserves other labels and checks the result. Removing a manifest entry leaves
the label in place. Case-only conflicts require manual review.

Give the owner's `LABEL_SYNC_TOKEN` metadata read and Issues write access to
all repositories, including future ones. Run `python3 scripts/sync_labels.py --minimum 23`
with the owner's GitHub CLI login to check without writing. Compare the project
count with Actions. The minimum guards against reduced visibility but cannot
detect every hidden repository. Review it after archiving projects. Rerun after
correcting access or drift. Successful changes persist across retries.

## Check default branch controls

For company discovery and individually enrolled college projects, follow the
[organisation governance guide](ORGANIZATION-GOVERNANCE.md). Each organisation
has its own credentials, pilot and activation switches.

Run `python3 -B scripts/governance.py` with the owner's authenticated GitHub CLI.
Use `--details` only in a private terminal. GitHub Actions gets counts only.
The checker reads active projects, including private projects and newly created
repositories. Investigate access if fewer than 23 active or 9 private are visible.
These minimums cannot detect every change in token scope.

Without a publisher ID, the report covers branch controls and exits 2.
Use `--app-id ID` for the reviewed GitHub App that publishes all three required
checks. Add `--plan` to preview the proposed ruleset offline. No settings change.
Exit 0 means the requested configuration was observed or the plan rendered.
Exit 1 means drift. Exit 2 means incomplete evidence or invalid input.

### Activate shared branch governance

Restrict the two Actions environments to the `main` branch before adding secrets.
Install a private GitHub App on all repositories with Checks write, Contents
and Pull requests read, and webhooks off. Save its PEM as
`GOVERNANCE_PRIVATE_KEY` in `governance-publisher`. In `governance-admin`,
save a fine-grained `GOVERNANCE_ADMIN_TOKEN` with Administration write and
Pull requests read, restricted to the private pilot first.

Set repository variables `GOVERNANCE_APP_ID`, `GOVERNANCE_CLIENT_ID`,
`GOVERNANCE_PILOT_ID` (numeric repository ID) and `GOVERNANCE_CI_PROFILES`.
Map repository IDs to trusted check names and numeric publisher IDs, for
example `{"123":{"tests":15368}}`. Use `"*"` only for a verified common
profile. Unmapped projects need a profile before enforcement.

For CircleCI commit statuses, grant the App **Commit statuses** read access
and approve the installation update. Use the exact context and bot login,
for example `{"123":{"ci/circleci: tests":"circleci-app[bot]"}}`.
The publisher checks the latest status for the PR commit against the bot's
numeric identity. A pending rerun, an unavailable status token or a different
sender blocks that CI check. A mixed profile requires every source to pass.

The publisher reports unmapped projects and withdraws any existing shared CI
pass on open default-branch PRs when a profile disappears. The rules
job still fails until every active project verifies. For a new project,
confirm the real PR check names and issuers before adding its profile.
Run the local audit with `--details` to identify missing protections.
Keep this output private. After repository discovery and pilot verification
succeed, the rules job logs one outcome per repository ID, with a branch name
only for public repositories. If the first discovery fails, or the pilot has no
profile, nothing is reported and the job stops. If pilot verification fails,
only the pilot is reported and the job stops. If the final inventory re-check
fails, outcomes were already logged. For other repositories, a missing profile,
missing publisher proof and a saved rule not applying to the branch are
distinct outcomes. The aggregate exit status is unchanged.

| Reason | Meaning |
| --- | --- |
| `effective_rules_match` | Saved and effective rules match the baseline. |
| `ci_profile_missing` | No CI profile maps to the repository. |
| `missing_current_publisher_proof` | No open PR carries current publisher proof. |
| `managed_ruleset_missing` | Verify mode found no managed ruleset and did not create one. |
| `configured_rules_mismatch`, `effective_branch_rules_mismatch`, `ruleset_*_mismatch` | A saved ruleset, or the rules applying to the branch, differ from the baseline. |
| `api_or_evidence_unavailable` | A GitHub API call or evidence check failed, so the repository is unverified. In apply mode the ruleset may already have been created before a later step failed. |

Other reasons name a repository, pull-request or merge-method precondition.

To inspect a named branch without publishing checks or changing settings:

```sh
python3 -B scripts/verify_governance_branch.py OWNER/REPO BRANCH
```

Use an authenticated GitHub CLI session. The report shows the observed branch
tip, whether GitHub marks the branch protected, and required check names and
source App IDs from active rulesets. Classic branch protection check names and
whether the checks passed on a PR are not included, and the report says so with
`"classic_protection": "not_inspected"`: an empty check list is not proof that
nothing is required. Keep the report private.

1. Run **Shared branch governance** in `publish` mode. Check a non-draft
   same-repository PR. Require successful CI and clean Codex and CodeRabbit
   summaries for its head. Push again and verify the old evidence cannot pass.
2. Once CI, review and labels pass again, run `apply`, then `verify`. Apply creates
   missing rules only with fresh PR proof. Verify reads saved and effective
   rules. Existing protections stay in place. Close the test PR without merging.
3. After pilot verification, extend admin access and set `GOVERNANCE_ROLLOUT`
   to `enabled`. The 15-minute schedule discovers active projects including new
   repositories. A project without a qualifying PR stays pending. Check the
   verified count and run the audit above before claiming full coverage.

Keep publishing while rolling back. Disable rollout first, then remove only
the verified shared ruleset where necessary. Stop publishing only once no
branch depends on the checks.

### PR classification

For a non-draft PR from a unique branch head in the same repository targeting
the default branch, use a title such as `fix(parser): handle empty input`.
The publisher maps `fix` to `type: bug`, `feat` to `type: feature` and `revert`
to `type: chore`. Other supported prefixes are `docs`, `chore`, `refactor`,
`perf`, `test`, `build`, `ci`, `security` and `enhancement`. Scope and a
breaking-change marker are optional.

The shared publisher uses `LABEL_SYNC_TOKEN` for PR label writes. It replaces
only obsolete shared types, adds [matching areas](.github/labeler.yml) and
leaves project labels, status, priority and existing areas alone. No area
match is required. The App reads the PR back before passing `governance/labels`.
The shared ruleset requires that check from the configured App. A changed
title or removed label on the same commit can leave an old result until
the next scheduled run. Run `publish` to refresh immediately.

<!-- AGENT-FIRST-WORKFLOW:START -->
## Portable validation

From this repository's root, use Python 3.11 or later with PyYAML 6.

```sh
python3 scripts/verify-community.py
python3 -B -m unittest discover -s scripts
git diff --check
git diff --cached --check
```

These commands check the template, forms and label manifest, run regression
tests and check unstaged and staged changes for whitespace errors. To compare
a local PR template, replace the example path in
`python3 scripts/verify-community.py --template path/to/local-template.md`.

Configured maintainers must also run the [verification wrapper](AGENTS.md#verification).
Record GitHub previews and hosted workflow results separately from local checks.
<!-- AGENT-FIRST-WORKFLOW:END -->
