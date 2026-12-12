# Contributing

Start with the README in the project you want to change. Follow its own
instructions and policies first. This guide supplies shared defaults for
projects maintained by [jscraik](https://github.com/jscraik).

## Choose where to start

| What you need | Where to go |
| --- | --- |
| Help using a project | Check the README and [support options](https://github.com/jscraik/.github/blob/main/SUPPORT.md). |
| Report a bug or suggest a change | Search open and closed issues, then choose **Issues → New issue** in the affected project. |
| Report an accessibility barrier | Use the [accessibility guide](https://github.com/jscraik/.github/blob/main/ACCESSIBILITY.md) to report a barrier or request another format. |
| Report misconduct | Follow the [code of conduct](https://github.com/jscraik/.github/blob/main/CODE_OF_CONDUCT.md) and use a private channel. |
| Report a possible security problem | Follow the [security policy](https://github.com/jscraik/.github/blob/main/SECURITY.md). Keep details out of public issues and pull requests. |

If Issues or Discussions are unavailable, use the project's documented
contact route. If you cannot find or use one, email <jscraik@brainwav.io>
with the repository name and a brief summary. You can ask for help without
a GitHub account.

## Before you open an issue

Choose the closest form available. For a bug, include the version or commit
if known, the shortest steps that show the problem, what you expected and
what happened. If you cannot identify a supported version, describe how
you installed the project. Remove credentials, personal data and private paths.

For a larger change, discuss the problem and proposed outcome with maintainers
before starting. Link an existing discussion where possible. A small correction
to a broken link can go straight to a pull request.

## Licensing

Check the target repository's licence and contribution terms before submitting.
Where the project has an existing licence, contributions are made under that
licence unless the project states different terms. If the terms are missing or
unclear, ask the maintainer to clarify them before contributing code or content.
Only submit material you have permission to share.

## Your first pull request

A pull request (PR) asks maintainers to review changes on a branch before
they become part of the project. Documentation fixes, tests, bug fixes,
reproducible performance improvements and clearer examples are welcome.

1. **Choose one task.** For example, correct an outdated setup command and
   verify that the replacement produces the documented result.
2. **Create a branch.** Start from the project's default branch. If you
   cannot push to the project, use a fork where permitted. If neither route
   is available, send a description of the proposed change through support.
3. **Make the change.** Keep unrelated edits separate. Update affected tests
   and documentation. Explain compatibility and migration steps for public
   API changes. Keep sensitive data out of logs and examples.
4. **Check your work.** Run the project's documented formatting, lint and
   test commands. Use its verification scripts when provided. Record the
   commands, results, environment and anything you could not check.
5. **Push the branch and open a PR.** Check the destination repository and
   base branch. Review **Files changed** for unrelated files or private data.
   Use a draft while required evidence is missing.
6. **Complete the description.** Use the target's PR template. Explain what
   changed, who is affected, how you verified it, how to recover and what
   reviewers should focus on. Check only statements you have verified.

## Pull requests

Use a Conventional Commits title unless the project specifies a different
format. Start with a change type, an optional area and a short action.

- `docs: correct the setup command`
- `fix(cli): preserve spaces in output paths`
- `test: cover keyboard navigation in settings`

If the template is empty, check the base branch and the project's contribution
guide. When the shared default applies, use the
[shared PR template](https://github.com/jscraik/.github/blob/main/.github/PULL_REQUEST_TEMPLATE.md)
and [PR Shepherd guide](https://github.com/jscraik/.github/blob/main/PR-SHEPHERD.md).
Keep the headings, fields and checklist in order. A SHA is the commit ID.
The base is the target revision, the head is the latest proposed revision
and the tested revision is the one you actually checked.

Under **Evidence**, use **AI assistance** to name the tool and describe what
it contributed, or state that no AI was used. Record human review separately
from automated checks. Include the commands, results and limits in the PR
description. Do not attach raw prompts or session logs.

## When a check fails

- **Missing tool or permission** — record the blocked command, reason and
  what remains untested. Ask the maintainer for the supported setup.
- **Failed test** — open the failed job, find the first relevant error,
  reproduce it where possible and rerun the affected checks after fixing it.
- **Stale evidence** — after a push, refresh the head commit ID and rerun
  affected checks. Explain any difference between the tested and proposed revisions.
- **Incomplete checklist** — check the PR description and any review tasks
  named in the log. Complete the work before ticking the box. If a bot control
  was counted as a task, link the failed job for the maintainer.

## Changing the shared defaults

Only for changes to `jscraik/.github`, use Python 3.11 or later with PyYAML 6
and run these commands from the repository root.

```sh
python3 scripts/verify-community.py
python3 -B -m unittest discover -s scripts
git diff --check
```

The first command checks the templates, forms, label manifest and issue chooser.
The second runs regression tests. The last checks unstaged changes for
whitespace errors. Use `git diff --cached --check` for staged changes.
Review the rendered forms separately and record any preview you could not
perform.

## Reviews

Reply to feedback with the change you made and how you checked it. If you
disagree, explain the trade-off and suggest an alternative. Maintainers may
ask you to narrow or split a change. Credit contributors in release notes
or changelogs where appropriate and respect their attribution preferences.
