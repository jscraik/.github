"""Expand Dots synthetic overrides into observations. No provider calls or media writes."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pr_evidence as validator

POLICY = validator.POLICY
CASES = Path(__file__).with_name("pr-evidence.cases.json")
SUITE = json.loads(CASES.read_bytes())
HEAD, BASE, OLD = "a" * 40, "b" * 40, "c" * 40


def stack(given):
    if given.get("stack") == "absent":
        return None
    count = int(given.get("layers", 2))
    heads = [{"number": i, "ref": f"topic-{i}", "sha": BASE if i == 1 else HEAD}
             for i in range(1, count + 1)]
    parents = ["main"] + [row["ref"] for row in heads[:-1]]
    if given.get("stack") == "wrong_parent":
        parents[-1] = "wrong"
    return dict(stack_id=None if given.get("stack") == "branches_only" else 8, ancestry_verified=True,
                trunk="main", trunk_sha=OLD, ordered_pr_heads=heads, parent_refs=parents,
                incomplete=int(given.get("saved", count)) < count)


def publication(g):
    return dict(approved=g.get("approval") != "missing" and g.get("share") != "unapproved",
                trusted_code=g.get("code") != "untrusted", write_access=g.get("privilege") == "write",
                unsafe=g.get("payload") in {"raw_receipt", "synthetic_secret", "private_screen"},
                raw_excluded=g.get("raw") == "private" and g.get("final") == "sanitised",
                privacy_checked=g.get("final") == "sanitised", private_frames=g.get("frames") == "private",
                unacknowledged=g.get("acknowledgement") == "lost" or g.get("upload") == "unacknowledged",
                remote_matches=g.get("remote") == "matching", preference=g.get("preference"),
                recording_permission=g.get("recording_permission", "granted") == "granted")


def observation(g):
    categories = [key for key in POLICY["requirements"] if g.get(key)]
    kind = next((k for k in POLICY["structure"] if g.get(k)), None)
    op = next((k for k in ("publish", "merge", "rollback") if g.get(k)), "evidence")
    if kind:
        op = "structure"
    elif "share" in g or "raw" in g:
        op = "publish"
    elif "preference" in g or "recording_permission" in g:
        op = "record"
    if "stack_layer" in categories or "stack_top" in categories:
        kind = "dependent_separable"
    data = dict(operation=op, version=g.get("version", POLICY["version"]),
                provider=g.get("provider", "verified"), categories=categories, reason=g.get("reason"),
                structure=kind or "independent", repository="owner/example", pr_number=2,
                head_sha=HEAD, comparison_base_sha=BASE, local=g.get("local"), hosted=g.get("hosted"),
                final_head=OLD if g.get("head") or g.get("hosted") == "old_head" else HEAD,
                final_base=OLD if g.get("parent") == "changed" else BASE, **publication(g))
    if kind == "dependent_separable":
        data["stack"] = stack(g)
    if op == "evidence":
        attach(data, g)
    return data


def attach(data, g):
    reports = {k: {f: "sample result" for f in POLICY["content"][k]}
               for k in validator.reports_for(data) if g.get(k) != "missing"}
    if g.get("benchmark") == "missing_baseline":
        reports["benchmark"].pop("baseline")
    if g.get("report") == "placeholder":
        reports["migration"]["validation"] = "TBD"
    if g.get("media") in ("stills", "unavailable"):
        reports.pop("demo", None)
    item = dict(id=1, repository=data["repository"], publisher="reviewer", type="generic",
                base=BASE, policy=POLICY["version"], reports=reports,
                source="actions" if g.get("reports") == "actions_upload" else "native",
                pr_number=3 if g.get("pr_number") == "other" else 2,
                commit_oid=OLD if g.get("commit_oid") == "prior_head" else g.get("commit_oid", HEAD))
    data["artifacts"] = [] if g.get("reports") == "none" or g.get("artifact") == "deleted" else [item]
    data["verified"] = {"1": dict(publisher="reviewer", categories=data["categories"],
                                  stack=data.get("stack"), digest=validator.digest(item))}
    if g.get("artifact") == "edited":
        item["reports"]["state_flow"]["states"] = "different content"
    hashes = ["d" * 64] if g.get("media") == "result" else ["e" * 64, "d" * 64]
    kinds = set(reports) & {"visual", "demo", "walkthrough"}
    data["verified"]["1"]["attachments"] = {key: hashes.copy() for key in kinds}
    data["media"] = {key: dict(attachment_sha256=hashes.copy(),
                         revision=OLD if g.get("video_revision") else HEAD,
                         baseline=None if g.get("baseline") == "absent" else BASE,
                         privacy=True, captions_if_spoken=True, playback=g.get("playback") != "failed",
                         audience=g.get("audience") != "denied", description=g.get("description") != "missing",
                         durability=g.get("link") != "expiring", result_matches_claim=not g.get("observed"))
                     for key in kinds}


class Decisions(unittest.TestCase):
    def test_digest_matches_documented_canonical_form(self):
        item = {"b": [1, "é"], "a": {"y": True, "x": None}}
        # Written out by hand, not produced by the validator: compact, sorted, ASCII-escaped.
        literal = b'{"a":{"x":null,"y":true},"b":[1,"\\u00e9"]}'
        self.assertEqual(validator.digest(item), hashlib.sha256(literal).hexdigest())

    def test_pinned_suite(self):
        self.assertEqual(hashlib.sha256(CASES.read_bytes()).hexdigest(),
                         "2b8764a6d68f58d270d760322ae467fa726c4c01650b54b7f078847351cf967e")
        self.assertEqual(SUITE["version"], POLICY["version"])
        self.assertEqual(len(SUITE["cases"]), 59)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.json"
            for obj, code in [(observation({"interaction": True}), 0), ({}, 1)]:
                path.write_text(json.dumps(obj))
                result = subprocess.run([sys.executable, "-I", "-B", validator.__file__, "--snapshot",
                                         str(path)], capture_output=True, text=True)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual(json.loads(result.stdout)["outcome"], "blocked" if code else "accepted")

    def test_observations_required(self):
        for key in ("verified", "provider", "final_head", "media", "categories", "artifacts"):
            case = observation({"interaction": True})
            del case[key]
            self.assertNotEqual(validator.decide(case)[0], "accepted", key)

    def test_provider_reads(self):
        pr = {"head": {"sha": HEAD}, "base": {"sha": BASE},
              "body": ("## Summary\n## Impact and risk\n## Evidence\n- PR artifacts: run\n- PR structure: independent\n"
                       "- Evidence categories: performance\n## Reviewer focus\n## Readiness")}
        item = dict(name="pr-evidence-run", creator={"login": "reviewer"}, id=5, type="generic",
                    commit_oid=HEAD, body=f"pr-evidence/v1\nBase: {BASE}\n## benchmark\n" +
                    "\n".join(f"- {key}: sample" for key in POLICY["content"]["benchmark"]))
        for rows, expected in [([], validator.MISSING), ([item], ("pending", "verify_again"))]:
            with patch.object(validator, "api", side_effect=[pr, [], rows, [], pr]):
                self.assertEqual(validator.github("owner/example", 2), expected)
        proof = observation({"performance": True})
        proof.update(stack=None, classification_reviewed=True)
        parsed = validator.parse_artifact("owner/example", 2, item)
        proof["verified"] = {"5": dict(publisher="reviewer", categories=["performance"],
                                      digest=validator.digest(parsed))}
        with patch.object(validator, "api", side_effect=[pr, [], [item], [item], [], pr]):
            self.assertEqual(validator.github("owner/example", 2, proof), ("accepted", "benchmark"))
        with patch.object(validator, "api", side_effect=[pr, [], [item], []]):
            self.assertEqual(validator.github("owner/example", 2, proof), ("pending", "verify_again"))
        with patch.object(validator, "api", side_effect=[pr, [], [item], [item], [], pr]):
            self.assertEqual(validator.github("owner/example", 2, dict(proof, head_sha=OLD)), validator.STALE)
        with patch.object(validator, "api", side_effect=[pr, [], [item], [{"open": True,
                          "pull_requests": [{"number": 2}]}], {}]), self.assertRaises(KeyError):
            validator.github("owner/example", 2)

    def test_ancestry_and_parent_checks(self):
        layers = stack({})
        rows = [dict(number=h["number"], head=h) for h in layers["ordered_pr_heads"]]
        listed = [{"open": True, "id": 8, "base": {"ref": "main"}, "pull_requests": rows}]
        responses = [listed]
        for row, parent, sha in zip(rows, layers["parent_refs"], [OLD, BASE], strict=True):
            head = dict(row["head"], repo={"full_name": "owner/example"})
            responses.extend([dict(number=row["number"], head=head, base=dict(ref=parent, sha=sha)),
                              dict(status="ahead", merge_base_commit={"sha": sha})])
        data = observation({"stack_top": True})
        for state, expected in [("ahead", "accepted"), ("diverged", "blocked")]:
            responses[-1]["status"] = state
            with patch.object(validator, "api", side_effect=responses):
                data["stack"] = validator.native_stack("owner/example", 2)
            self.assertEqual(validator.structure(data)[0], expected)

    def test_previous_template_still_passes_description_gate(self):
        import test_verify_community as community
        body = community.example()
        old = "\n".join(line for line in body.splitlines() if not line.startswith(
            ("- PR structure:", "- Evidence categories:", "- PR artifacts:")))
        community.VERIFY(community.SOURCE, old, community.HEAD, community.BASE)

    def test_changed_stack_during_read(self):
        pr = {"head": {"sha": HEAD}, "base": {"sha": BASE},
              "body": ("## Summary\n## Impact and risk\n## Evidence\n- PR artifacts: exempt\n"
                       "- PR structure: independent\n- Evidence categories: backend\n## Reviewer focus\n## Readiness")}
        with patch.object(validator, "api", return_value=pr), patch.object(
                validator, "native_stack", side_effect=[None, stack({})]):
            self.assertEqual(validator.github("owner/example", 2), validator.STALE)

    def test_changed_bytes_and_required_baseline(self):
        data = observation({"interaction": True})
        data["media"]["demo"]["attachment_sha256"][1] = "f" * 64
        self.assertEqual(validator.decide(data), validator.STALE)
        data = observation({"visual_reproduction": True, "interactive_feature": True,
                            "media": "result", "baseline": "absent"})
        self.assertEqual(validator.decide(data), validator.INVALID)

    def test_result_only_demo_does_not_waive_other_baselines(self):
        for category in ("static_ui", "responsive", "interaction", "animation",
                         "accessibility_interaction", "integrated_interaction"):
            with self.subTest(category=category):
                data = observation({category: True, "interactive_feature": True,
                                    "stack_top": category == "integrated_interaction",
                                    "media": "result", "baseline": "absent"})
                self.assertEqual(validator.decide(data), validator.INVALID)

    def test_result_only_demo_with_matched_screenshots(self):
        data = observation({"static_ui": True, "interactive_feature": True})
        demo = data["media"]["demo"]
        demo["baseline"] = None
        demo["attachment_sha256"] = demo["attachment_sha256"][-1:]
        data["verified"]["1"]["attachments"]["demo"] = demo["attachment_sha256"].copy()
        self.assertEqual(validator.decide(data), ("accepted", "visual+demo"))

    def test_reuse_requires_approval(self):
        data = observation({"publish": True, "acknowledgement": "lost", "remote": "matching"})
        self.assertEqual(validator.decide(data), ("accepted", "reuse_existing"))
        self.assertEqual(validator.decide(dict(data, approved=False)), validator.UNKNOWN)

    def test_crlf_artifact_preserves_original_hash(self):
        body = f"pr-evidence/v1\r\nBase: {BASE}\r\n## benchmark\r\n- baseline: 120\r\n"
        row = dict(body=body, id=1, type="markdown", commit_oid=HEAD, creator={"login": "author"})
        parsed = validator.parse_artifact("owner/example", 2, row)
        self.assertEqual(parsed["reports"], {"benchmark": {"baseline": "120"}})
        self.assertEqual(parsed["base"], BASE)
        self.assertEqual(parsed["body_sha256"], hashlib.sha256(body.encode()).hexdigest())

    def test_ambiguous_recovery_and_preference(self):
        data = observation({"publish": True, "acknowledgement": "lost",
                            "remote": "matching", "provider": "access_denied"})
        self.assertEqual(validator.decide(data), validator.DENIED)
        data = observation({"preference": "always", "interaction": True})
        self.assertEqual(validator.decide(dict(data, format="screenshot")), ("pending", "offer_once"))

    def test_stack_automatic_requirements(self):
        data = observation({"stack_top": True})
        self.assertEqual(validator.decide(data), ("accepted", "layer+cumulative"))
        data["stack"]["parent_refs"][1] = "main"
        self.assertEqual(validator.decide(data), ("blocked", "STACK_UNVERIFIED"))


def fixture_test(case):
    def exercise(self):
        data = observation(case["given"])
        actual = validator.decide(data)
        if case["given"].get("inputs") == "identical":
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "input.json"
                path.write_text(json.dumps(data))
                proc = subprocess.run([sys.executable, "-I", "-B", validator.__file__, "--snapshot",
                                       str(path), "--advisory"], capture_output=True, text=True, check=True)
                result = json.loads(proc.stdout)
                self.assertEqual(actual, (result["outcome"], result["action"]))
                self.assertEqual(actual[0], case["given"]["local"])
                self.assertEqual(result["outcome"], case["given"]["hosted"])
                actual = ("accepted", "parity")
        self.assertEqual(actual, (case["outcome"], case["action"]))
    return exercise


for case in SUITE["cases"]:
    setattr(Decisions, "test_" + case["id"].replace("-", "_"), fixture_test(case))

class AdvisoryWorkflow(unittest.TestCase):
    def test_trusted_code_for_stack_parent(self):
        import yaml
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        workflow = yaml.safe_load((root / ".github/workflows/require-checklist.yml").read_text())
        job = workflow["jobs"]["artifact-advisory"]
        self.assertIs(job["continue-on-error"], True)
        self.assertEqual(set(workflow["permissions"].values()), {"read"})
        checkout = job["steps"][0]["with"]
        self.assertEqual(checkout["ref"], "refs/heads/${{ github.event.repository.default_branch }}")
        self.assertIs(checkout["persist-credentials"], False)
        self.assertIn("--advisory", job["steps"][-1]["run"])
        self.assertNotIn("pull_request.base.sha", str(job))
        self.assertNotIn("pull_request.head.sha", str(job))
