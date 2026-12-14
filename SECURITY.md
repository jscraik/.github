# Security policy

**Report suspected security problems privately to the affected project.**
Keep sensitive details out of public issues, discussions, pull requests
and review comments.

Follow the project's own security policy first. This shared policy covers
repositories owned by [jscraik](https://github.com/jscraik).

## How to report

1. In the affected repository, go to **Security → Advisories**. Choose
   **Report a vulnerability** if available. Keep the conversation there.
2. If you can't find or use that option, email <jscraik@brainwav.io>.
   Send only the repository name and a brief, non-sensitive summary.
   Ask how to transfer sensitive evidence privately before sharing it.

Each repository controls whether private reporting is available.
This shared policy doesn't enable it.

The same inbox accepts [accessibility reports](https://github.com/jscraik/.github/blob/main/ACCESSIBILITY.md)
and [conduct reports](https://github.com/jscraik/.github/blob/main/CODE_OF_CONDUCT.md#reporting).
Use the linked guidance for each. The summary limit applies only to
security reports by email.

## What to include

In the private report, tell us what happened and who might be affected.

- Which repository, component and release, tag or commit, if known?
- Which environment and settings did you use? Were they the defaults?
- What did you expect and what did you see?
- What short, safe example or steps explain the problem? Redact sensitive
  details. You don't need a working exploit.
- If you like, suggest a mitigation or tell us whether you'd like public credit.

Use made-up examples for credentials, tokens, account details, personal
information and private content. Check screenshots, logs, traces and AI
conversations before sharing. Omit raw transcripts, private source and
production data. If sensitive information appears, stop collecting it.
Report where it appeared without copying it.

## Supported versions and configurations

Check the project's security policy, README and release notes for supported
versions, maintenance branches, deployment modes and backport rules.
Use a commit ID if there are no releases. If you're unsure, report the
version you used. Maintainers will assess whether it's affected. There's no
shared release window or guaranteed backport.

## What to report

Report concerns about project code, official releases, default settings or
documented integrations. Explain who or what acted and what you expected
them to be able to do. If you're unsure, report it anyway and state your
assumptions. Examples include the following.

- Someone sees another user's private data or acts outside their permissions.
- An agent, skill or plugin treats a document, model output or tool response
  as permission to go beyond the user's request.
- A development tool or CI workflow exposes private material in logs or
  artefacts, changes files outside the agreed scope or publishes without approval.

Where relevant, maintainers should document supported environments, trusted
inputs, permissions, data handling and release approvals in the project.

For an issue confined to a third-party service, report privately to that
provider. If the project's integration contributes, report that part to
the project too. Use ordinary support for non-sensitive bugs with no security impact.

## Good-faith research and limits

We welcome responsible reports. Only check environments and data you own
or have explicit permission to use. This policy grants no permission to test
other people's systems or accounts or access private data. Avoid disruption,
destructive actions, social engineering and physical testing. Stop if you
encounter unexpected access or risk of harm. Ask privately if scope is unclear.

## What happens next

Maintainers aim to acknowledge reports as soon as practical, assess impact
and affected versions, and ask follow-up questions privately. If confirmed,
they'll coordinate a fix or mitigation, discuss release and disclosure timing
with you and publish an advisory when appropriate. Keep details private
during coordination.

Response and remediation times depend on impact, maintainer availability
and project support. Ask for updates in the same private thread. Maintainers
will discuss credit preferences before naming you publicly.
