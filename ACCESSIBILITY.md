# Accessibility

Can't finish a task or need another format? Email <jscraik@brainwav.io>
with the project name and what would help. You don't need a GitHub account,
a screenshot or a medical explanation.

Use the project's own accessibility page if it has one. Otherwise, this guide
applies to projects maintained by [jscraik](https://github.com/jscraik).

## Report a barrier

To report publicly, go to **Issues → New issue** in the affected repository.
Choose **Bug report** or the closest form. Email us if the tracker is unavailable,
the form gets in your way or you'd prefer to talk privately.

A short example is enough to start.

> In the settings window I can reach Cancel with the Tab key, but I cannot
> reach Save. I have to use a mouse to save my changes.

These questions can help you describe the problem in either format.

- Which project, page, command or version were you using?
- What were you trying to do? What happened instead?
- Could you finish another way? What would make it easier?
- If useful, which device, browser, input method or assistive technology did you use?

Remove personal details, credentials and private project content from examples.

This inbox also accepts private conduct reports. For security concerns, use the
project's private reporting route first. Send only a brief, non-sensitive summary
if you need the [security email fallback](https://github.com/jscraik/.github/blob/main/SECURITY.md#how-to-report).

## What happens next

The maintainer reviews the task and may ask for details. Follow up in the
same issue or email thread. Keep private reports private unless the reporter
agrees to share a redacted summary. Document any workaround and its limits.

## Check a change

Can people complete the task with their preferred input and output methods?
Choose the checks that fit your change.

- **Web and desktop** — Use the keyboard throughout. Check focus order,
  visible focus, labels, errors, zoom and contrast. Check that screen readers
  announce important changes.
- **Mobile** — Try touch controls, larger text and a screen reader.
  Offer an alternative to gestures.
- **Docs and media** — Use descriptive headings and links. Describe meaningful
  images and diagrams in words. Caption videos and transcribe audio.
- **Command-line tools and agents** — Explain results, errors and recovery
  in text. Avoid relying on colour, animation or symbols alone. Test prompts
  and confirmations with the keyboard.
- **Libraries and APIs** — Check that examples, generated references and
  errors explain the next step without relying on visuals.

Record the task, version, environment, expected and actual results and anything
untested. After a fix, repeat the task and say whether the barrier remains.
Automated checks can supplement manual tests.

## Project coverage and known barriers

This guide makes no claim of conformance or universal compatibility.
Check the project's README, release notes and issues for tested environments,
known barriers and workarounds. Email the maintainer if details are missing.

A local `ACCESSIBILITY.md` replaces this default on GitHub. Add one if coverage,
contacts or support routes differ. Include the reporting route, tested tasks
and environments, barriers, workarounds, owner and last review date.
Update it when a release changes those details.
