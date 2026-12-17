# Shared dependency audit

Use the same OSV runner in CircleCI, GitHub Actions and Codex Cloud. Skills SDK
PR [#217](https://github.com/jscraik/skills-sdk/pull/217) is the evidence
reference. Existing pip-audit, npm audit, security checks and independent
review retain their roles.

## Declare the lockfile inventory

Commit `.osv-audit.json` at the repository root. List every supported tracked
lockfile by repository-relative path. The initial profile covers public npm
registry packages in package-lock versions 2 and 3 and public PyPI packages
in `uv.lock`. Each installed npm dependency must include an explicit
`resolved` URL under `https://registry.npmjs.org/`. Regenerate lockfiles
with `omit-lockfile-registry-resolved` disabled before enrolment so the
runner can verify the registry source. Each entry also requires SHA-512
integrity. During preparation the runner sends package names and versions
to the public npm registry and checks each tarball URL and integrity value
against the registry's version record. A failed lookup blocks preparation.

Each declared lockfile must contain at least one supported registry package.
An empty lockfile or one with only a local root blocks the audit before
scanning. The error names the file. Receipt verification applies the same rule.

For lockfile v2, the legacy `dependencies` tree must match `packages` at
each installed path, including nested packages and aliases. Regenerate the
lockfile if either view omits an entry or disagrees on the version, tarball
URL or integrity. Lockfile v3 needs only the modern package inventory.

Keep the prepared `npm-registry.json` with the trusted inputs outside the
candidate checkout. Offline runs compare all locked artifacts with that
file. Prepare again when the artifact inventory changes. Receipts covering
only npm use schema 2.

For `uv.lock`, preparation requests each registry package's release metadata
from `pypi.org`. Every locked wheel and source distribution must match the
release's file type, URL, SHA-256 and byte size. Keep `pypi-registry.json`
with the trusted inputs outside the checkout. Offline runs require that
manifest to match the complete locked artifact inventory. Receipts covering
PyPI, including mixed inventories, require schema 3. Rerun preparation and
validation when upgrading from an earlier schema.

An editable uv project root is recorded separately. Its reported findings
count when checking the scanner exit code. Only registry dependencies
contribute findings to the acceptance decision.

```json
{
  "lockfiles": ["package-lock.json"]
}
```

An undeclared lockfile, an unsupported recognised format, an unavailable
snapshot, an unexpected package source or incomplete coverage blocks the
audit. Extend and test a new format before enrolling a repository that needs
it. Each report reconciles distinct package names and versions, including
transitive dependencies.

## Establish who controls the CI gate

Treat a PR-editable caller as advisory. Before relying on a result for
merge, verify that the platform selects a reviewed caller independently
of the candidate. A check name and publisher alone cannot prove which
workflow ran. This also applies to a required job that depends on the audit.

Pin the runner to the reviewed full commit SHA. Run the audit on each candidate
that can enter the required PR gate, including documentation-only changes.
Retain the provider's existing merge or merge queue revision checks.

### CircleCI

Add a foreground job to the existing PR workflow. Restore the checked
candidate or prepared merge, fetch and check out the reviewed runner SHA
from `jscraik/.github` into a separate directory, and verify its SHA before
execution. Use Python 3.12 and curl. Call the runner in that job.

```bash
python3 -B "$AUDIT_RUNNER/scripts/osv_audit.py" run \
  --repository "$PWD" --candidate "$CIRCLE_SHA1" --evidence "$AUDIT_EVIDENCE"
```

Pass the verified pull request head as the candidate if the provider exposes
it under a different variable. The runner compares it with the checked-out
revision or the second parent of its prepared merge. Persist the report and
receipt for the same workflow. Add the audit job to the prerequisites of the
existing required validation job only when the provider enforces that
dependency outside the candidate's control.

### GitHub Actions

The shared `dependency-audit.yml` is a reusable `workflow_call` callee.
Pinning its SHA protects the selected implementation only after invocation.
An ordinary PR workflow provides advisory feedback even when GitHub Actions
is the expected publisher.

For enforcement, require an independently controlled caller through an
active organization or enterprise ruleset on the target branch. Verify the
caller repository ID, workflow path and full commit SHA against a reviewed
record outside the PR. The example below uses illustrative values for the
caller, separate from the reusable workflow's pin.

```json
{
  "type": "workflows",
  "parameters": {
    "workflows": [{
      "repository_id": 123456789,
      "path": ".github/workflows/required-dependencies.yml",
      "sha": "0123456789abcdef0123456789abcdef01234567"
    }]
  }
}
```

Review the caller at that exact revision. It must cover `pull_request` and
`merge_group` for queued merges, invoke the reviewed full SHA of the callee
without optional conditions, and propagate failures. Verify the effective
rule, applicable bypasses and successful run for the tested revision.
Confirm a missing or failed invocation blocks merging even when a same-name
status passes. Keep the integration advisory wherever this proof is missing.

[GitHub workflow rules](https://docs.github.com/en/rest/orgs/rules)
and [supported events](https://docs.github.com/en/enterprise-cloud@latest/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/troubleshooting-rules#supported-ruleset-workflow-events)

## Codex Cloud preflight

Use Cloud Setup Companion to confirm the selected environment, repository
revision, interpreter and network policy. Put the pinned runner and scanner
in the environment setup. Prepare a snapshot using allowed access for each
declared ecosystem. An environment snapshot carries these inputs for offline
execution, but the advisory data still expires 24 hours after its published
modification time.

```bash
python3 -B "$AUDIT_RUNNER/scripts/osv_audit.py" prepare \
  --repository "$PWD" --inputs "$OSV_INPUTS"
python3 -B "$AUDIT_RUNNER/scripts/osv_audit.py" scan \
  --repository "$PWD" --inputs "$OSV_INPUTS" --evidence "$AUDIT_EVIDENCE"
```

Run preparation in a fresh input directory. Run scan against the committed
candidate with a new evidence directory. It verifies the prepared scanner
hash, snapshot checksums and freshness before use and makes no downloads.
Prepare fresh inputs if a saved snapshot expires. Verify the positive and
expired cases in a fresh task from the saved environment before claiming
Cloud readiness. Keep Cloud results as preflight evidence and use the
provider job for required checks.

## Audit evidence and handoff

- **Codestyle.** Adopt the command in the repository's maintained validation
  route and bind the relevant files through its existing policy. Test
  omissions, stale snapshots and exact commit mismatches at the caller.
- **KISS Flow Check.** Trace the committed inventory, prepared inputs,
  scanner output, receipt and required CI job. Inspect one pass and one
  rejection through the same entrypoint.
- **GitHub Governance.** Verify the effective rule and independently selected
  caller on the protected branch. Record any missing caller proof as advisory.

The receipt records the candidate, tested revision, scanner version, advisory
sources and timestamps, lockfile and report hashes, package counts and findings.
Use `verify` with the same candidate to recheck stored evidence. Reject a
missing, incomplete or expired receipt. Rerun preparation to refresh expired
advisories. Keep independent review and release checks separate.

## Stacked pull requests

The scheduled publisher checks enrolled public stacks from the default
branch to each child. Dots requires this on every PR. After restacking,
push updated layers in order. Refresh body evidence and wait for the next
governance run. Missing, draft, ambiguous or disconnected parents block
the child. Private stacks stay blocked pending a private runner.

Use governance.py with --plan --app-id ID and repeat --stack-base for
each parent branch. Include main for Dots. Review this additive plan and
verify the effective rules require governance/ci and governance/osv from
the selected App. Keep existing review, CI and release checks. Retire
obsolete targets after the stack closes. Rendering changes no live rules.

The OSV external ID binds the lowercase repository, PR number, parent
branch, parent SHA and head SHA using a SHA-256 digest of the compact JSON
array. Recheck the earliest advisory expiry and current revisions before
merge. Scheduled refresh has latency and GitHub does not expire a green check.

### Audit limits

The Linux job reserves five minutes of its 30-minute timeout for cleanup.
Each repository gets at most six minutes and six candidate attempts, oldest
PR first. More than 100 open PRs blocks that repository. Each isolated worker
gets 150 seconds. The declaration can use up to 64 KiB and the 16 supported
lockfiles together can use up to 8 MiB and 5,000 package identities, including
local entries counted per lockfile. An incomplete candidate gets no proof.
The publisher checks completed proofs even if another repository times out.
Review oversized inventories before increasing these limits.
