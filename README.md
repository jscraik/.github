# Shared GitHub Community Files

Default support, contribution and issue/PR templates for repositories owned by
[jscraik](https://github.com/jscraik).

## Get help or contribute

- **Using a project:** start with that project's README and docs.
- **Questions or an inaccessible intake route:** read [Support](SUPPORT.md) or email <jscraik@brainwav.io>.
- **Reporting a bug or proposing a feature:** use the project's issue form or its documented public intake route.
- **Contributing a change:** read the project's guidance and [Contributing](CONTRIBUTING.md).
<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:3112e896a831808ca8a8c9ee5e415a4fed73c65e1975b3f555e3cd43810815c6 -->

- **Reporting a vulnerability:** follow the project's security policy. If it has none, use the [shared security policy](SECURITY.md).

<!-- /coderabbit-ai-generated:v1 -->

## What repositories inherit

GitHub uses supported community files from this public `.github` repository when
a repository owned by the account does not provide its own file of that type.

| Resource | Behaviour |
| --- | --- |
| [Accessibility](ACCESSIBILITY.md), `CODE_OF_CONDUCT.md`, `CONTRIBUTING.md`, `SECURITY.md`, `SUPPORT.md` | Supported default community files, subject to repository overrides. |
| Issue/PR templates, issue chooser and discussion category forms | Shared defaults where the repository has not supplied its own configuration. Discussion forms require Discussions to be enabled in the destination. |
| `FUNDING.yml` | Shared funding configuration where applicable. |
| `GOVERNANCE.md` | A reference for projects that explicitly adopt it. |
| Workflow files and label configuration | Require explicit configuration and adoption; they are not deployed to other repositories by community-file inheritance. |
| A project's licence | Must be supplied by that project; there is no inherited default licence. |

For supported files, GitHub checks the destination repository's `.github/`, root
and `docs/` locations before falling back to this repository. A valid local issue
template or issue-template configuration overrides the whole shared issue-template
configuration. See [GitHub's default community file rules](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file).

## Deciding what belongs in a project

Shared defaults work for public and private repositories owned by this account.
They are displayed by GitHub. Clones, release archives and packages do not
contain inherited files. Use links to the shared files when no local copy exists.

| Decision | What to verify |
| --- | --- |
| Use the shared conduct policy | The reporting contact, rules and enforcement process apply to this project. |
| Use the shared contribution guide | The project README or linked local instructions still provide setup, test commands and review requirements. |
| Use the shared security policy | The project's support commitments and reporting route match. Keep product-specific versions, boundaries and exceptions local. |
| Keep a local copy | A build, distribution, offline reader, compliance rule or local tool needs a real file. Maintain the project's own licence and agent instructions locally. |
| Keep a local form | Project automation relies on different fields or stricter checks. Verify the full issue chooser when any issue form or config is local. |

Before retiring a local requirement, check the project's default branch for
overrides and links to the old path. Record the shared file URL and reviewed
revision, verify the displayed result in GitHub and check local tooling. If
evidence is missing, leave the requirement in place. A stale or inaccessible
override needs review. It cannot be assumed to fall back to the shared file.

For a repository using the default issue forms, verify that each referenced
label exists here and in the destination. A labels manifest alone does not
create labels. For discussions, match category slugs in the destination.
Private vulnerability reporting depends on the project's settings. We leave
GitHub's built-in private form in place unless a project provides its own.
A [custom private form](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository)
can also change required API submissions.

## Templates available here

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:e3079626cfe200f18395e76c3ebcfd104f5f036db707e06686d31c9ccd6e4e8b -->

The issue forms cover bug reports, feature requests, documentation and internal
tasks. The PR template asks for a summary, impact and risk, evidence, reviewer
focus, and readiness. Template presence does not prove that a checklist or review
requirement is enforced.

<!-- /coderabbit-ai-generated:v1 -->

Discussion category forms cover Q&A, ideas, announcements and show-and-tell.
This repository's support route is email; do not assume that its Discussions
area is enabled merely because form files exist.

## Automation: explicit adoption

The files in `.github/workflows/` are workflows for this repository. They are not
an automatically inherited CI suite for every repository in the account.

- **Label sync:** `.github/workflows/label-sync.yml` names its target repositories
  explicitly and reads `LABEL_SYNC_TOKEN`. Review those targets and the existing
  credential's permissions before enabling or extending cross-repository sync.
- **PR title and checklist checks:** adopt the intended workflow in each consuming
  repository and verify a real run before requiring its check in branch rules.
- **PR labels:** configure the consuming repository's paths and labels explicitly.

For organisation workflow templates, GitHub provides a separate
[`workflow-templates` mechanism](https://docs.github.com/en/actions/how-tos/reuse-automations/create-workflow-templates).
That mechanism is distinct from the ordinary workflow files stored here.

## Maintainer checks

1. Check that a project's public help and security routes are usable.
2. Review local overrides before expecting shared templates to appear.
3. Keep the explicit label-sync target list current, including archive and rename decisions.
4. Verify each adopted workflow in its destination repository before claiming enforcement.
5. Match each project's support and governance commitments to its actual maintenance policy.

The label-sync workflow is triggered by changes to its configured workflow or
label manifest on `main`; it does not run for every unrelated push. Its current
configuration keeps pruning disabled.

<!-- AGENT-FIRST-WORKFLOW:START -->
## Portable validation

The [shared PR template](.github/PULL_REQUEST_TEMPLATE.md) follows the Skills SDK
master and supports [PR Shepherd](PR-SHEPHERD.md). Use Python 3.11+ with PyYAML 6
and run `python3 scripts/verify-community.py` at the repository root. This checks
the templates, forms and label manifest locally. GitHub rendering and live enforcement
need separate verification. For configured maintainer checks, follow
[the verification instructions](AGENTS.md#verification).
<!-- AGENT-FIRST-WORKFLOW:END -->
