# Workflows and labels

[Shared community files](README.md) can appear in a project without a local
copy. Workflows and labels need separate setup. Project maintainers choose
which checks to adopt. The account owner manages the shared label catalogue.

## Set up project workflows

1. Choose the checks the project needs. Review the [PR title workflow](.github/workflows/pr-title.yml)
   and [checklist workflow](.github/workflows/require-checklist.yml). The
   [evidence job](README.md#pull-request-evidence) reads the base branch's
   [template](.github/PULL_REQUEST_TEMPLATE.md) and [checker](scripts/verify_pr.py).
   Make sure both are present in the adopting repository. The advisory job
   uses the default branch's [validator](scripts/pr_evidence.py) and
   [policy](scripts/pr-evidence.v1.json). It warns if the validator is absent.
2. For [PR labelling](.github/workflows/pr-labeler.yml), configure
   [path rules](.github/labeler.yml) and check the labels exist in the project.
3. Verify the expected jobs and labels on a real PR before requiring any check.
   Organisations can also provide [workflow templates](https://docs.github.com/en/actions/how-tos/reuse-automations/create-workflow-templates).

## Check the shared label catalogue

The [label sync workflow](.github/workflows/label-sync.yml) runs daily, on
manual dispatch and after changes on `main` to the [manifest](.github/labels.yml),
workflow, sync script or its tests. It covers enabled, unarchived jscraik
repositories, including private projects and excluding forks.

Give the owner's `LABEL_SYNC_TOKEN` metadata read and Issues write access to
all repositories, including future ones. To check the catalogue without
writing, use the owner's authenticated GitHub CLI session, Python 3.11 or
later and PyYAML 6. From the root of this repository, run

```sh
python3 -B scripts/sync_labels.py --minimum 23
```

Check that the verified count equals the total in the final summary.
Compare the project count with Actions and the owner's inventory. The
minimum guards against reduced visibility but cannot detect every hidden
repository. Review it after archiving projects.

## Apply and verify label changes

The workflow uses `--apply`. It creates or updates shared labels by name,
preserves other labels and verifies the result. Removing an entry from
the manifest leaves the label in place. Review case-only conflicts manually.
If verification fails, correct access or drift and rerun the check.
Successful changes persist across retries.

## PR classification

For a non-draft PR from a unique branch head in the same repository targeting
the default branch, use a title such as `fix(parser): handle empty input`.
The publisher maps `fix` to `type: bug`, `feat` to `type: feature` and `revert`
to `type: chore`. Other supported prefixes are `docs`, `chore`, `refactor`,
`perf`, `test`, `build`, `ci`, `security` and `enhancement`. Scope and a
breaking-change marker are optional.

The [branch governance publisher](BRANCH-GOVERNANCE.md) uses
`LABEL_SYNC_TOKEN` for PR label writes. It replaces
only obsolete shared types, adds [matching areas](.github/labeler.yml) and
leaves project labels, status, priority and existing areas alone. No area
match is required. The App reads the PR back before passing `governance/labels`.
The shared ruleset requires that check from the configured App. A changed
title or removed label on the same commit can leave an old result until
the next scheduled run. Run `publish` to refresh immediately.
