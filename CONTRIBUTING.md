# Contributing

Start with the project's README and local rules. These defaults apply to
projects maintained by [jscraik](https://github.com/jscraik).

## Choose where to start

| I want to… | Where to go |
| --- | --- |
| Get help | Check the README and [support options](https://github.com/jscraik/.github/blob/main/SUPPORT.md). |
| Report a bug or suggest a change | Search open and closed issues, then choose **Issues → New issue** in the project. |
| Report a barrier or request another format | See [Accessibility](https://github.com/jscraik/.github/blob/main/ACCESSIBILITY.md). |
| Report misconduct | Use a private route in the [code of conduct](https://github.com/jscraik/.github/blob/main/CODE_OF_CONDUCT.md). |
| Report a possible security problem | Follow the [security policy](https://github.com/jscraik/.github/blob/main/SECURITY.md). Keep details out of public issues and pull requests. |

If Issues or Discussions are unavailable, use the project's contact route.
If you can't find or use it, email <jscraik@brainwav.io> with the repository
name and a brief summary. You don't need a GitHub account to ask for help.

## Before you open an issue

Choose the closest form. For a bug, give the shortest steps to reproduce it,
what you expected and what happened. Include the version or commit if known.
If you're unsure, tell us how you installed it. Remove credentials, personal
data and private paths.

Discuss larger changes with maintainers before starting. Explain the problem,
the outcome you want and link any existing discussion. A broken link can go
straight to a pull request.

## Licensing

Check the project's licence and contribution terms. Contributions use the
existing licence unless the project specifies other terms. If terms are
missing or unclear, ask the maintainer before contributing code or content.
Only share material you have permission to submit.

## Your first pull request

A pull request (PR) asks maintainers to review your branch. We welcome clearer
examples, docs, tests, bug fixes and reproducible performance improvements.

1. **Pick one task.** Try correcting an outdated setup command and checking
   that it produces the documented result.
2. **Branch from the default branch.** If you can't push to the project,
   use a fork where allowed. If neither works, describe your change to support.
3. **Make the change.** Keep unrelated edits separate. Update tests and docs.
   For public API changes, explain compatibility and migration. Keep sensitive
   data out of examples and logs.
4. **Check your work.** Run the project's formatting, lint and test commands
   and any verification scripts. Record commands, results, environment and gaps.
5. **Push and open a PR.** Check the destination and base branch. Review
   **Files changed** for unrelated edits or private data. Use a draft while
   required evidence is missing.
6. **Fill in the project's template.** Explain the change, who it affects,
   how you checked it, how to recover and where reviewers should look.
   Tick only statements you've verified.

## Pull requests

Unless the project says otherwise, use a Conventional Commits title.
Give the change type, optional area and a short action.

- `docs: correct the setup command`
- `fix(cli): preserve spaces in output paths`
- `test: cover keyboard navigation in settings`

If the description is empty, check the base branch and contribution guide.
Where the shared default applies, use the
[shared PR template](https://github.com/jscraik/.github/blob/main/.github/PULL_REQUEST_TEMPLATE.md)
and [PR Shepherd guide](https://github.com/jscraik/.github/blob/main/PR-SHEPHERD.md).
Keep headings, fields and checkboxes in order.

A SHA identifies a commit. **Base** is the target, **head** is your latest
proposal and **tested** is the commit you checked.

Under **Evidence**, include commands, results and limits. In **AI assistance**,
name the tool and what it did, or say you used no AI. Distinguish human review
from automated checks. Leave out prompts and session logs.

## When a check fails

- **Missing tool or permission** — Give the blocked command, reason and
  untested work. Ask the maintainer about the supported setup.
- **Failed test** — Find the first relevant error in the job. Reproduce it
  where possible, fix it and rerun affected checks.
- **Stale evidence** — After a push, update the head ID and rerun affected
  checks. Explain any difference between the tested and proposed commits.
- **Incomplete checklist** — Check the description and review tasks named
  in the log. Finish each task before ticking it. If a bot control counted
  as a task, link the failed job for the maintainer.

## Changing the shared defaults

Only for `jscraik/.github`, run these commands from the repository root with
Python 3.11+ and PyYAML 6 (`python3 -m pip install 'PyYAML>=6,<7'`, in a
virtual environment if you prefer).

```sh
python3 scripts/verify-community.py
python3 -B -m unittest discover -s scripts
git diff --check
```

These check the templates, forms, labels and issue chooser, run regression
tests and check unstaged whitespace. Use `git diff --cached --check` for staged
changes. Review rendered forms separately and record any missing previews.

## Reviews

Explain what you changed and how you checked it. If you disagree, explain
the trade-off and suggest an alternative. Maintainers may ask you to narrow
or split the change. Credit contributors in release notes or changelogs
where appropriate and respect their attribution preferences.
