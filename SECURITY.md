# Security policy

**Report suspected security problems privately.** Do not post sensitive details
in public issues, discussions, pull requests or review comments.

This is the shared reporting policy for repositories owned by
[jscraik](https://github.com/jscraik). If the affected project publishes its
own security policy, follow that policy first.

## How to report

1. Open the **affected repository** on GitHub. Under **Security**, select
   **Advisories** and then **Report a vulnerability** if that button is available.
   Keep the conversation in the private report.
2. If that route is unavailable or inaccessible, email <jscraik@brainwav.io>.
   Include the repository name and a brief, non-sensitive summary. Ask for
   a suitable private transfer method before sharing sensitive evidence.

The same inbox receives [accessibility reports](https://github.com/jscraik/.github/blob/main/ACCESSIBILITY.md)
and [conduct reports](https://github.com/jscraik/.github/blob/main/CODE_OF_CONDUCT.md#reporting).
For those reports, follow the linked guidance. The non-sensitive summary
requirement applies to the security fallback above.

The shared policy does not enable private reporting in individual repositories.
If you reached this page from another project, report to that project.

## What to include

- Repository, affected component and release, tag or commit if known.
- Environment and relevant configuration, including whether defaults were used.
- What you expected, what you observed and who or what could be affected.
- The minimum safe steps or redacted example needed to explain the behaviour.
  A working exploit is not required.
- Optional suggestions for mitigation and whether you want public credit.

Replace real credentials, tokens, account details, personal information and
private content with synthetic examples. Check screenshots, logs, traces and
AI conversations for sensitive material before sharing. Omit raw transcripts,
private source and production data. If sensitive information is exposed,
stop collecting it and report where it appeared without copying it.

## Supported versions and configurations

Check the affected project's security policy, README and release notes for
supported versions, maintenance branches, deployment modes and backport rules.
Projects without releases can identify affected code by commit. If support
is unclear, report the issue with the version you used. Maintainers will
assess applicability. This shared policy sets no universal release window
or guarantee of a backport.

## What to report

Report suspected failures in project code, official releases, default
configurations or documented integrations. Explain which user, maintainer,
automated process or external service was involved and what boundary was crossed.
Examples include the following.

- A user can see another user's private data or perform an action outside
  their permissions.
- An agent, skill or plugin treats a document, model output or tool response
  as permission to act beyond the user's request.
- A development tool or CI workflow exposes private material in logs or
  artefacts, changes files outside the agreed scope or publishes without
  the required approval.

Where applicable, project maintainers should document supported environments,
trusted inputs, permission limits, data handling and release approvals locally.
Report a concern even if a boundary is unclear. Describe any assumptions.

For an issue entirely within a third-party service, use that provider's private
reporting route. If this project's integration contributes to the impact,
report that portion here as well. Use the project's ordinary support route
for non-sensitive bugs with no security impact.

## Good-faith research and limits

We welcome responsible reports. Limit checks to environments and data you own
or have explicit permission to use. This policy grants no permission to test
other people's systems or accounts, or to access private data. Avoid disruption,
destructive actions, social engineering and physical testing. Stop if you
encounter unexpected access or risk of harm. Ask privately if scope is unclear.

## What happens next

Maintainers aim to acknowledge reports as soon as practical, assess the impact
and affected versions, and request clarification through the private channel.
If confirmed, maintainers will coordinate a fix or mitigation, discuss release
and disclosure timing with the reporter, and publish an advisory when appropriate.
Please keep details private while that coordination takes place.

Response and remediation times depend on impact, available maintainers and
project support. If you need an update, follow up in the same private thread.
Maintainers will discuss credit preferences before naming a reporter publicly.
