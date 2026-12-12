# Accessibility

If you cannot complete a task or need information in another format, email
<jscraik@brainwav.io>. Include the project name and what would help. You can
ask for help without a GitHub account, a screenshot or a medical explanation.
This inbox also receives private conduct reports and serves as the fallback
for security reports. Send only a non-sensitive summary when using the
security fallback.

This is the shared guidance for projects maintained by
[jscraik](https://github.com/jscraik). Use the affected project's own
accessibility page when it provides one.

## Report a barrier

For a public report, open **Issues** in the affected repository, choose
**New issue** and select **Bug report** or the closest available form.
If the tracker is unavailable, the form itself is a barrier or you prefer
a private conversation, use the email address above.

Copy the prompts below into an email or use them to complete the issue form.
A short description is enough to start.

- **Project and version** — Which project, page, command or release were you using?
- **Task** — What were you trying to do?
- **Barrier** — Where did you get stuck? What happened instead of what you expected?
- **Impact** — Could you finish the task another way? What would make it easier?
- **Optional context** — Which device, browser, input method or assistive technology did you use?

For example, “In the settings window I can reach Cancel with the Tab key,
but I cannot reach Save. I have to use a mouse to save my changes.”

Remove personal details, credentials and private project content before
sharing examples. For a suspected security issue, follow the affected
project's security policy or the
[shared private reporting guidance](https://github.com/jscraik/.github/blob/main/SECURITY.md).

## What happens next

The project maintainer reviews the affected task and may ask for more detail.
Follow up on the original issue or in the same email thread. Keep private
reports private unless the reporter agrees to share a redacted summary.
If a workaround is available, document its steps and limitations.

## Check a change

Our goal is for people to complete the main tasks with their preferred input
and output methods. Choose the checks that apply to the change.

- **Web and desktop interfaces** — Complete the task using the keyboard.
  Check focus order, visible focus, labels, error messages, zoom and contrast.
  Check that screen readers announce important changes.
- **Mobile interfaces** — Check touch controls, enlarged text and the task
  with a screen reader. Provide an alternative to gesture-only actions.
- **Documentation and media** — Use descriptive headings and links. Provide
  text alternatives for meaningful images, captions for video and transcripts
  for audio. Explain diagrams in words.
- **Command-line tools and agents** — Make results understandable without
  colour, animation or symbols alone. Explain errors and recovery in text.
  Make prompts and confirmation choices usable from the keyboard.
- **Libraries and APIs** — Check that examples, generated references and
  error messages explain the next step without relying on a visual example.

Record the task, version, environment, expected result, observed result and
anything untested. For a fix, repeat the original task and report whether
the barrier remains. Automated checks can supplement manual testing.

## Project coverage and known barriers

This shared page makes no claim of conformance or universal compatibility.
Check the project's README, release notes and issue tracker for tested
environments, known barriers and workarounds. If information is missing,
ask the maintainer using the contact above.

Maintainers can add a project-specific `ACCESSIBILITY.md` when coverage,
contacts or support routes differ. Include the reporting route, tested tasks
and environments, known barriers, workarounds, owner and last review date.
Update it when a release changes those details. A local page replaces this
shared default on GitHub.
