"""Isolated tests. No hosted claims are produced."""
from datetime import datetime, timedelta, timezone
import json
import unittest
from unittest.mock import patch

import evidence_shadow as s


class Shadow(unittest.TestCase):
    def setUp(self):
        self.subject = dict(repository="jscraik/test", repository_id=42, author=s.OWNER,
                            pr_number=6, head_sha="a"*40, comparison_base_sha="b"*40,
                            version="pr-evidence/v1", structure="independent", stack=None,
                            categories=["interactive_feature"], artifacts={
                                "9": dict(publisher=s.OWNER, digest="e"*64, reports=["demo"])})
        self.media = dict.fromkeys(s.shared.POLICY["capture"]["checks"], True)
        self.media.update(actor=s.OWNER, artifact="9", frames=183, consent=True,
                          independent_reviewer_verified=False, revision="a"*40,
                          attachment_sha256=["d"*64])
        self.review = dict(subject=s.shared.digest(self.subject), classification_reviewed=True,
                           checked_at=datetime.now(timezone.utc).isoformat(),
                           audience="sole_owner", media={"demo": self.media})
        self.info = dict(id=42, private=True, owner=dict(type="User", login=s.OWNER))
        for obj, key, value in [(s, "repository", self.info),
                                (s.shared, "api", [dict(login=s.OWNER)])]:
            mock = patch.object(obj, key, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)

    def proof(self):
        return s.binding(self.subject, self.review)

    def test_demo(self):
        with patch.object(s, "readback", return_value=["d"*64]):
            proof = self.proof()
        self.assertIsNone(s.shared.check_media({**self.subject, **proof}, "demo", proof["verified"]["9"]))
        self.assertFalse(proof["media"]["demo"]["independent_reviewer_verified"])

    def test_replaced_media(self):
        asset = "36815f4f-e48f-4003-a727-f5cb585b803d"
        self.media["asset_ids"] = [asset]
        item = dict(reports=dict(demo=dict(video="https://github.com/user-attachments/assets/"+asset)))
        self.subject["artifacts"]["9"]["digest"] = s.shared.digest(item)
        s.shared.api.return_value = [dict(id=9)]
        with patch.object(s.shared, "parse_artifact", return_value=item), patch.object(s.subprocess, "run") as run:
            run.return_value.stdout = b"replacement"
            with self.assertRaises(ValueError):
                s.readback(self.subject, "demo", "9", self.media)
            self.media["attachment_sha256"] = [s.hashlib.sha256(b"replacement").hexdigest()]
            self.assertEqual(s.readback(self.subject, "demo", "9", self.media), self.media["attachment_sha256"])

    def test_changed(self):
        for field in ("head_sha", "comparison_base_sha", "stack", "artifacts", "categories",
                      "repository_id", "policy", "body", "validator"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                s.binding(dict(self.subject, **{field:"changed"}), self.review)

    def test_eligibility(self):
        for key, value in [("private", False), ("id", 2), ("owner", dict(type="Organization"))]:
            with patch.object(s, "repository", return_value=dict(self.info, **{key:value})):
                with self.assertRaises(ValueError):
                    self.proof()
        s.shared.api.return_value.append(dict(login="another"))
        with self.assertRaises(ValueError):
            self.proof()

    def test_expired_or_future(self):
        for hours in (-25, 1):
            self.review["checked_at"] = (datetime.now(timezone.utc)+timedelta(hours=hours)).isoformat()
            with self.assertRaises(ValueError):
                self.proof()

    def test_receipt_expires_during_readback(self):
        stamp = datetime.fromisoformat(self.review["checked_at"])
        expires = stamp + timedelta(hours=24)
        with patch.object(s, "datetime", wraps=datetime) as clock, \
                patch.object(s, "readback") as readback:
            clock.now.return_value = expires - timedelta(seconds=1)

            def finish_download(*args):
                clock.now.return_value = expires
                return ["d"*64]

            readback.side_effect = finish_download
            with self.assertRaisesRegex(ValueError, "refresh proof"):
                self.proof()
            readback.assert_called_once()

    def test_bad_playback(self):
        for field in ("privacy", "consent", "playback", "frames", "actor", "audience",
                      "independent_reviewer_verified"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                s.binding(self.subject, dict(self.review, media={"demo":dict(self.media, **{field:None})}))

    def test_signed_ref(self):
        sha = "a"*40
        verification = dict(verified=True, reason="valid", signature="-----BEGIN SSH SIGNATURE-----")
        row = dict(sha=sha, committer=dict(login=s.OWNER),
                   commit=dict(verification=verification, message=s.PREFIX+json.dumps(self.review)))
        def read():
            s.shared.api.side_effect = [dict(object=dict(sha=sha)), row]
            return s.signed_review("jscraik/test", 6)
        self.assertEqual(read(), (sha, self.review))
        verification["verified"] = False
        with self.assertRaises(ValueError):
            read()
        verification["verified"] = True
        row["committer"]["login"] = "different"
        with self.assertRaises(ValueError):
            read()

    def test_refresh_uses_only_bound_current_artifacts(self):
        repo = self.subject["repository"]
        self.info["full_name"] = repo
        current = dict(id=9, name="pr-evidence-demo", commit_oid="a"*40,
                       creator=dict(login=s.OWNER), updated_at="today")
        old = dict(current, id=8, commit_oid="c"*40)
        pr = dict(state="open", number=6, user=dict(login=s.OWNER),
                  head=dict(sha="a"*40, ref="feature"), base=dict(sha="b"*40, ref="main"),
                  body="## Summary\n\n## Impact and risk\n\n## Evidence\n- PR structure: independent\n"
                       "- Evidence categories: interactive_feature\n- PR artifacts: 9\n\n## Reviewer focus\n\n## Readiness\n")
        def api(repo, path, many=False):
            if path == "pulls/6":
                return pr
            if path.startswith("collaborators"):
                return [dict(login=s.OWNER)]
            return [current] if path == "pulls/6/artifacts?commit_oid=current" else [old, current]

        s.shared.api.side_effect = api
        item = dict(id=9, publisher=s.OWNER, reports={"demo": {}})
        with patch.object(s.shared, "native_stack", return_value=None), \
                patch.object(s.shared, "parse_artifact", return_value=item), \
                patch.object(s, "readback", return_value=["d"*64]), \
                patch.object(s.shared, "decide", return_value=("accepted", "demo")) as decide:
            self.review["subject"] = s.shared.digest(s.snapshot(repo, 6))
            with patch.object(s, "signed_review", return_value=("sha", self.review)):
                self.assertEqual(s.evaluate(repo, 6, "a"*40), ("accepted", "owner_decode_verified"))
            self.assertEqual(decide.call_args.args[0]["artifacts"], [item])
            current["commit_oid"] = "c"*40
            with self.assertRaises(ValueError):
                s.snapshot(repo, 6)

    def test_changed_after_validation(self):
        with patch.object(s, "readback", return_value=["d"*64]), \
                patch.object(s, "collect", side_effect=[(self.subject, [], ""), ({}, [], "")]), \
                patch.object(s, "signed_review", return_value=("sha", self.review)), \
                patch.object(s.shared, "github", return_value=("accepted", "demo")):
            with self.assertRaises(ValueError):
                s.evaluate("jscraik/test", 6, "a"*40)

    def test_trivial(self):
        subject = dict(self.subject, artifacts={}, categories=["trivial_docs"])
        review = dict(self.review, subject=s.shared.digest(subject), media={}, audience="none")
        self.assertEqual(s.binding(subject, review)["verified"], {})
        review["classification_reviewed"] = False
        with self.assertRaises(ValueError):
            s.binding(subject, review)
