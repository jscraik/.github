# Shared GitHub community files

This public repository supplies defaults for [jscraik](https://github.com/jscraik)'s
public and private repositories. Start with the project's README and local policies.

- For help or an inaccessible reporting route, see [Support](SUPPORT.md) or email <jscraik@brainwav.io>.
- For a bug or feature request, use the affected project's issue chooser.
- For a suspected vulnerability, follow the project's security policy or the
  [shared security policy](SECURITY.md). Keep details out of public issues.

## Shared policies and templates

| Purpose | Files |
| --- | --- |
| Community | [Accessibility](ACCESSIBILITY.md), [Code of conduct](CODE_OF_CONDUCT.md), [Contributing](CONTRIBUTING.md), [Security](SECURITY.md), [Support](SUPPORT.md) |
| Issues | [Chooser](.github/ISSUE_TEMPLATE/config.yml), [Bug report](.github/ISSUE_TEMPLATE/01-bug-report.yml), [Feature request](.github/ISSUE_TEMPLATE/02-feature-request.yml), [Documentation](.github/ISSUE_TEMPLATE/03-documentation.yml), [Internal task](.github/ISSUE_TEMPLATE/04-task.yml) |
| Pull requests | [Shared PR template](.github/PULL_REQUEST_TEMPLATE.md) |
| Discussions | [Q&A](.github/DISCUSSION_TEMPLATE/q-a.yml), [Ideas](.github/DISCUSSION_TEMPLATE/ideas.yml), [Announcements](.github/DISCUSSION_TEMPLATE/announcements.yml), [Show and tell](.github/DISCUSSION_TEMPLATE/show-and-tell.yml) |
| Sponsorship | [Funding configuration](.github/FUNDING.yml) |

## How GitHub chooses a default

GitHub checks the destination repository first. For files that allow several
locations, it checks `.github/`, the repository root and then `docs/`. If the
file is missing, GitHub repeats that search here. Files with a prescribed
location follow their own rules. See [GitHub's default community file rules](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file).

- A valid local form or even a local `.github/ISSUE_TEMPLATE/config.yml` replaces
  the **entire shared issue chooser**. Check all forms and labels together.
- Discussion forms belong in `.github/DISCUSSION_TEMPLATE/`. Enable Discussions
  in the destination and match the category slugs. Funding uses `.github/FUNDING.yml`.
- Private vulnerability reporting depends on project settings. This repository
  leaves GitHub's built-in form in place. A [custom reporting form](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository)
  can change which fields API callers must supply.

GitHub displays inherited files without adding them to the project's history,
clones, packages or downloads. Keep the project's licence, [agent instructions](AGENTS.md),
setup commands and review requirements local. Adopt [Governance](GOVERNANCE.md)
explicitly if it applies.

## Before removing a duplicate

**Codestyle still requires local copies** of `CODE_OF_CONDUCT.md`,
`CONTRIBUTING.md` and `SECURITY.md`. Accepting verified GitHub defaults for
these checks is proposed work. Keep the files while those checks apply.

1. Inspect the project's default branch for overrides. Compare reporting contacts,
   conduct enforcement, supported versions and contribution steps. Keep any
   project-specific commitments and stricter automation.
2. Check links, build scripts, offline documentation and distribution requirements.
   Keep a local file where a tool or reader needs it. Otherwise use the shared
   URL and record the reviewed revision and previous local path in the PR.
3. Propose the removal in the owning project. Run its checks and preview the
   affected GitHub forms without submitting. A local override on the default
   branch can hide the shared version until the change merges.
4. Verify the live policy links, issue chooser or new PR description after merge.
   If the expected content is missing, revert the removal and check again.

## Pull request evidence

The template follows the Skills SDK layout. [PR Shepherd](PR-SHEPHERD.md)
explains how to complete it. Keep the five sections and seven checklist items
in order. Under **Evidence**, give the full base, head and tested commit IDs,
environment, exact commands, outcomes and limitations. Explain any revision gap.
Name the AI tool, its contribution and the human review still needed, or state
that no AI was used. Keep chat IDs, transcripts and private receipts out of the PR.

The [checklist workflow](.github/workflows/require-checklist.yml) has two jobs.

- **Evidence** runs the checker and template from the PR's base commit. It checks
  the description, revision references, command outcomes and completed checklist.
  Refresh the evidence after each push. Reviewers still need to verify the claims.
- **Checklist** also checks tasks in comments. Optional tasks and recognised
  CodeRabbit controls are excluded. Complete the work before ticking each box.

A draft can fail while evidence is incomplete. Passing both jobs does not grant
merge approval.

## Automation requires separate adoption

GitHub does not install these workflows or labels in other repositories.
Configure [PR titles](.github/workflows/pr-title.yml), checklist enforcement and
[PR labelling](.github/workflows/pr-labeler.yml) with the project's own
[path rules](.github/labeler.yml). Verify a real run before requiring a check.
GitHub also supports [organisation workflow templates](https://docs.github.com/en/actions/how-tos/reuse-automations/create-workflow-templates).

[Label sync](.github/workflows/label-sync.yml) targets named repositories.
Review the targets, including renamed or archived projects, and the permissions
of `LABEL_SYNC_TOKEN` before extending sync. Changes to the workflow or
[label manifest](.github/labels.yml) on `main` trigger sync with pruning disabled.
Verify the labels in each destination before relying on them in issue forms.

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
