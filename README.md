# Shared GitHub community files

This repository provides community policies and templates for
[jscraik](https://github.com/jscraik)'s public and private repositories.
GitHub uses these defaults when a project has no local equivalent.
Start with the affected project's README and local policies.

## Start here

| If you want to… | Start with… |
| --- | --- |
| Report a bug or request a feature | Open an issue in the affected project. If you need help or can't use a form, see [Support](SUPPORT.md) or email <jscraik@brainwav.io>. |
| Report a security problem | Use the project's private reporting route or the [shared security policy](SECURITY.md). Keep details out of public issues. |
| Contribute a change | Read [Contributing](CONTRIBUTING.md), [prepare PR evidence](#pull-request-evidence) and [run local checks](#portable-validation). |
| Adopt shared files | Find the [policies and templates](#shared-policies-and-templates), then [check which defaults apply](#how-github-chooses-a-default). |
| Administer repositories | Choose the [automation and governance guide](#automation-and-governance) for your task. |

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

Follow [PR Shepherd](PR-SHEPHERD.md). Keep the five sections and six checklist
items in order. Under **Evidence**, give full base, head and tested commit IDs,
environment, exact commands, results and limits. Explain any revision gap.
Name the AI tool, its contribution and outstanding human review, or say no AI
was used. Omit chat IDs, transcripts and private receipts.

The [checklist workflow](.github/workflows/require-checklist.yml) runs three jobs.

| Job | What it checks |
| --- | --- |
| `evidence` | Uses the base commit's template and checker to validate the description, revisions, command results and completed checklist. Refresh evidence after each push. |
| `checklist` | Checks tasks in the description and comments. It skips tasks marked `(optional)` and bot controls with a recognised hidden `checkboxId` marker. Finish each task before ticking it. |
| `artifact-advisory` | Uses the default branch's validator to inspect PR stacks and artifacts. [Advisory findings](PR-SHEPHERD.md#stack-and-artifact-advisory) do not block submission or merge. |

Drafts can fail while evidence is incomplete. Reviewers still need to
verify the claims. Passing checks alone does not authorise a merge.

<a id="automation-requires-separate-adoption"></a>
<a id="check-default-branch-controls"></a>
<a id="activate-shared-branch-governance"></a>
<a id="pr-classification"></a>

## Automation and governance

GitHub doesn't install workflows or labels when a project inherits community
files. Adopt automation separately and verify a real run before requiring a check.

- [Workflows and labels](WORKFLOWS-AND-LABELS.md) covers project setup,
  label synchronisation and how PR titles and paths affect labels.
- [Personal branch governance](BRANCH-GOVERNANCE.md) covers read-only checks,
  [pilot activation](BRANCH-GOVERNANCE.md#activate-shared-branch-governance),
  rollout, diagnostics and rollback for jscraik repositories.
- [Organisation governance](ORGANIZATION-GOVERNANCE.md) covers company discovery
  and individually enrolled college projects. Each organisation has its own
  credentials, pilot and activation switches.
- [Shared dependency audit](OSV-AUDIT.md) explains lockfile checks and OSV evidence.

<!-- AGENT-FIRST-WORKFLOW:START -->
## Portable validation

Run these checks from this repository's root with Python 3.11 or later and
[PyYAML 6](CONTRIBUTING.md#changing-the-shared-defaults).

```sh
python3 -B scripts/verify-community.py
python3 -B -m unittest discover -s scripts
git diff --check
git diff --cached --check
```

Look for `PASS` from the template, forms and label checks, then `OK` from
the regression tests. Both Git checks are silent when they find no whitespace
errors in unstaged and staged changes.

To compare a local PR template, replace the example path in
`python3 -B scripts/verify-community.py --template path/to/local-template.md`.

Configured maintainers must also run the [verification wrapper](AGENTS.md#verification).
Record GitHub previews and hosted workflow results separately from local checks.
<!-- AGENT-FIRST-WORKFLOW:END -->

## Licence and reuse

This repository has no licence file. Check the destination project's
[licence and contribution terms](CONTRIBUTING.md#licensing). If the terms
for reuse are unclear, [ask the maintainer](SUPPORT.md) before copying files.
