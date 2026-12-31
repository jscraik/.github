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

npm workspace members and their `node_modules` link entries have no registry
artifact, so they skip the source and integrity checks. A link must be a
`node_modules` entry whose target is listed in the lockfile and matches a
pattern in the root `workspaces` field. Other links and `file:` directories
outside those patterns block the audit. Dependencies installed for a
workspace are checked like any other registry package. Receipts list each
versioned member under `local_roots`.

A bundled dependency ships inside its parent's tarball and has no `resolved`
URL or `integrity` of its own. The runner accepts an `inBundle` entry only
inside a registry package that passes both checks and reaches it through
`bundleDependencies`, directly or through other bundled packages.
Preparation also requires the registry's version record to declare that
bundle. Bundled versions are scanned for advisories, but they come from the
lockfile: the runner does not unpack the tarball to confirm them.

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
branch to each child. Standalone PRs still need OSV evidence when the effective
default branch rules require `governance/osv`. The auditor and publisher
check those rules independently. If the lookup fails, they retain the OSV
requirement.
For an enrolled standalone private PR, the supervisor uses the existing
read-only installation token to fetch the two revisions into a temporary
bare repository. The scanner receives no token. Its output stays private
and only the edge digest and expiry leave the job. Failed fetches, stale
edges and incomplete scans supply no proof.

After restacking,
push updated layers in order. Refresh body evidence and wait for the next
governance run. Missing, draft, ambiguous or disconnected parents block
the child. Private stacks stay blocked pending a private runner.

### Protect each merge target

A scheduled status can stay green past its expiry. Do not rely on that status
alone to authorize a merge. The following setup is separate from installation.
Keep stack merging disabled until the whole route has been reviewed.

1. Run `python3 scripts/governance.py --plan --app-id PUBLISHER_ID --merge-app-id MERGER_ID --stack-base BRANCH`
   with numeric IDs and repeat the branch flag for each literal target. Include
   the default branch when it is a merge target. The output contains two additive branch rulesets. Applying
   either needs separate approval. Keep every existing protection in place.
2. Review and apply both rulesets together. Only the dedicated merger App may
   bypass the update restriction, and only through a PR. No actor can bypass
   the companion strict CI and OSV checks. Verify the effective rules and
   confirm that a direct merge is blocked before enabling the workflow.
3. In jscraik/.github, restrict the stack-merge environment to trusted main,
   require independent reviewer approval, prohibit self-review and protect
   workflow changes. Store the dedicated App key only in this environment
   as STACK_MERGE_PRIVATE_KEY. Restrict its installation to the intended repos.
   Set STACK_MERGE_CLIENT_ID, STACK_MERGE_OWNER and STACK_MERGE_TARGETS.
   The last variable maps each exact repository to its numeric repository ID,
   allowed base branches and trusted publisher App ID, for example
   `{"example/repo":{"id":7,"branches":["main"],"publisher":12}}`.
4. Only after authorized activation, set the repository variable
   STACK_MERGE_ENABLED to true. Each manual dispatch requests a real squash
   merge. First complete all review and release gates, then obtain explicit
   merge approval for the exact PR, head, base branch and base SHA. Never
   dispatch as a test. The workflow reads the current chain and App results,
   checks the target again and submits only that head. Missing, expired,
   ambiguous or nearly expired evidence (120 seconds or less) blocks it.
   After a timeout check GitHub before considering a new approval.

The OSV external ID binds the lowercase repository, PR number, parent
branch, parent SHA and head SHA using a SHA-256 digest of the compact JSON
array. The verifier checks the earliest expiry across the live chain.
Disabling the workflow leaves protected targets locked. Retire obsolete
rules only through a separately authorized policy change.

### Audit limits

The Linux job reserves five minutes of its 30-minute timeout for cleanup.
Each repository gets up to six minutes and six new attempts. The starting
repository and eligible PR rotate by workflow run number. Draft or detached
layers do not take slots. The audit first reuses unexpired successes from
the configured publisher for the exact edge, without extending expiry.
This lets stacks deeper than six build up evidence across runs. The inventory
limit is 100 open PRs per repository. All layers must be valid at once.
A time budget or expiring parent can require another run.

Each isolated worker gets 150 seconds. The declaration can use up to 64 KiB.
At most 16 lockfiles can use 8 MiB and 5,000 package identities in total,
including local entries counted per lockfile. An incomplete candidate gets
no proof. Completed proofs survive a timeout in another repository.
