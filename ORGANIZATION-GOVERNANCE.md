## Organisation governance

The existing personal workflow still runs separately. Its minimum inventory
is 23 eligible repositories including nine private ones. The organisation
workflow starts disabled. It never inherits the personal publisher or admin
credentials.

| Owner | Discovery | Enable variable | Expansion variable |
| --- | --- | --- | --- |
| brAInwav-io | All visible active, non-fork projects | BRAINWAV_GOVERNANCE | BRAINWAV_ROLLOUT |
| DNColleges-Curriculum | Explicit numeric repository IDs only | COLLEGE_GOVERNANCE | COLLEGE_ROLLOUT |

### Audit before activation

Run `python3 -B scripts/governance.py --details` locally with the maintainer
account. Set `GOVERNANCE_OWNER` to the exact organisation login for one run.
For the college also set `GOVERNANCE_REPOSITORY_IDS` to the approved decimal
IDs separated by commas without spaces. Omit both variables for personal
projects. Supply `--app-id` only after independently confirming that owner's
publisher. Exit 2 means unknown, including when no publisher is supplied.
Exit 1 means drift and exit 0 means configured. Compare counts against the
owner's inventory. Company discovery requires GitHub's public and owned
private repository counts. Missing counts or incomplete visibility block
verification. Publisher output alone covers only the installation. Compare
it with the admin inventory before claiming full coverage. Keep details private.

### Enable one owner at a time

1. Have the owner approve a dedicated GitHub App with checks write, contents
   and PRs read, plus statuses read for CircleCI where necessary. Install it
   for all company projects or only explicitly enrolled college projects.
   Keep college App and token access limited to that same selection.
2. Create main-only environments named `governance-<owner>-publisher` and
   `governance-<owner>-admin` using the exact login. Set matching environment
   secrets `ORG_APP_ID`, `ORG_PILOT_ID` (private repository ID) and
   `ORG_CI_PROFILES` (same verified bindings as personal governance).
   For the college set `ORG_REPOSITORY_IDS` in both and use only explicit
   profile keys. Keep all these secrets at environment scope.
3. Set `ORG_CLIENT_ID`, `ORG_PRIVATE_KEY` and `ORG_LABEL_SYNC_TOKEN` only in
   the publisher environment. Set `ORG_ADMIN_TOKEN` only in the admin
   environment. Use separate owner-scoped maintainer tokens for label writes
   and for administration write with PR read. Verify the shared label manifest
   with `python3 -B scripts/sync_labels.py` under the same local owner settings
   before publication and whenever adding a project. Use `--apply` only for
   authorised label changes. The publisher classifies PRs separately.
4. Set only the owner's enable variable to `enabled`. Run **Organisation
   governance** on main in publish mode. Check the pilot's CI, review and label
   results on the current PR head. Run apply then verify. Existing rules
   remain in place. Without a passing proof, creation is blocked.
5. After pilot verification set the expansion variable to `enabled`. Every
   15 minutes the workflow discovers projects and attempts additive enforcement
   with fresh proof. Unmapped projects remain pending. New college projects
   require explicit enrollment in the installation, token scopes and both
   environments. Verify inventory and effective rules after each change.

Disable the owner's enable variable to stop new runs. This leaves existing
protections in force. Restore the publisher promptly if required checks stall.

### Troubleshoot queued runs and missing settings

Manual and scheduled runs share a queue for each organisation. A busy
publisher for one owner leaves the other owner's queue available. Check
pending runs before retrying a manual operation.

Each job checks for its own required settings before checkout. If a setting
is unavailable, compare the job's deployment environment with the owner and
role above. Check the secret name, scope and availability for that run.
A listed secret alone does not confirm delivery. Never print its value.
Passing this check confirms presence only. Token creation still checks
the App credentials. The stack audit keeps its read-only token and only
a successful audit supplies OSV proofs to the publisher.
