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

## Use the existing CI gate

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
existing required validation job.

### GitHub Actions

Call `jscraik/.github/.github/workflows/dependency-audit.yml@<reviewed-full-sha>`
from the repository's existing PR workflow. Include `merge_group` if merge
queues are enabled. Configure the existing required validation job to depend
on the audit or require the observed audit check from the expected GitHub
App. The reusable workflow checks out its runner at the workflow revision
and uses read-only contents access.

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
- **GitHub Governance.** Read the live ruleset and branch protection and
  verify that the observed provider check reaches the protected branch.
  Record any missing rule or unverified reporting app for the maintainer.

The receipt records the candidate, tested revision, scanner version, advisory
sources and timestamps, lockfile and report hashes, package counts and findings.
Use `verify` with the same candidate to recheck stored evidence. Reject a
missing, incomplete or expired receipt. Rerun preparation to refresh expired
advisories. Keep independent review and release checks separate.
