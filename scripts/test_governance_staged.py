"""Verify staged coverage and status evidence without live credentials."""
import json
import os
import unittest
from unittest.mock import patch

import publish_governance as pub
import reconcile_governance as admin
from test_governance_rollout import APP, CHECKS, HEAD, PR, PROJECT, run

NAME = "ci/circleci: tests"
BINDINGS = {NAME: pub.CIRCLECI, "lint": 1}
GOOD = {"context": NAME, "creator": {"type": "Bot", "login": pub.CIRCLECI,
                                    "id": pub.CIRCLECI_ID}, "state": "success"}


class StatusTests(unittest.TestCase):
    def test_binding(self):
        pub.validate(BINDINGS, APP)
        for invalid in ({"lint": pub.CIRCLECI}, {NAME: "other"}, {"ci/circleci: ": pub.CIRCLECI}):
            with self.assertRaises(ValueError):
                pub.validate(invalid, APP)

    @patch.dict(os.environ, {"STATUS_READ_TOKEN": ""})
    def test_unavailable(self):
        self.assertFalse(pub.ci_success("repo", HEAD, {}, []))
        self.assertFalse(pub.ci_success("repo", HEAD, BINDINGS, [run("lint", 1)]))
        self.assertTrue(pub.ci_success("repo", HEAD, {"lint": 1}, [run("lint", 1)]))

    @patch.dict(os.environ, {"STATUS_READ_TOKEN": "fixture"})
    @patch("publish_governance.subprocess.run")
    def test_newest_result_and_identity(self, command):
        def check(batches, runs):
            command.return_value.stdout = json.dumps(batches)
            return pub.ci_success("repo", HEAD, BINDINGS, runs)

        lint = [run("lint", 1)]
        self.assertTrue(check([[GOOD], [dict(GOOD, state="pending")]], lint))
        self.assertIn(f"repo/commits/{HEAD}/statuses?per_page=100", command.call_args.args[0])
        self.assertFalse(check([[GOOD]], []))
        self.assertFalse(check([[]], lint))
        for change in ({"state": "pending"}, {"state": "failure"}, {"creator": None},
                       {"context": NAME.upper()}, {"creator": dict(GOOD["creator"], id=1)},
                       {"creator": dict(GOOD["creator"], type="User")}):
            self.assertFalse(check([[dict(GOOD, **change)], [GOOD]], lint))


PROJECTS = {"7": dict(PROJECT, private=True), "8": dict(PROJECT, id=8),
            "9": dict(PROJECT, id=9)}
CONFIG = ("7", APP, {"7": {"test": 1}, "8": {"lint": 1}})


@patch.dict(os.environ, {"GITHUB_OUTPUT": "", "ROLLOUT": "enabled", "MODE": "apply"})
class CoverageTests(unittest.TestCase):
    @patch.dict(os.environ, {"PILOT_ID": "7", "APP_ID": str(APP)})
    def test_status_token_uses_decoded_provider_values(self):
        os.environ["CI_PROFILES"] = r'{"7":{"ci/circleci: tests":"circleci-app\u005bbot\u005d"}}'
        self.assertTrue(pub.needs_status_token())
        os.environ["CI_PROFILES"] = json.dumps({"7": {pub.CIRCLECI: 1}})
        self.assertFalse(pub.needs_status_token())

    @patch.dict(os.environ, {"ROLLOUT": "", "MODE": "verify"})
    @patch("reconcile_governance.contract", return_value=("7", APP, {"*": {"test": 1}}))
    @patch("reconcile_governance.targets", return_value={"7": PROJECTS["7"]})
    @patch("reconcile_governance.reconcile")
    def test_verify_rejects_wildcard_only_pilot(self, reconcile, targets, contract):
        with self.assertRaisesRegex(ValueError, "Missing pilot profile"):
            admin.main()
        reconcile.assert_not_called()

    @patch("publish_governance.contract", return_value=("7", APP, {"*": {"test": 1}}))
    @patch("publish_governance.inventory", return_value=PROJECTS)
    @patch("publish_governance.revoke_unmapped")
    def test_pilot_requires_explicit_profile(self, revoke, inventory, contract):
        with self.assertRaisesRegex(ValueError, "Missing pilot profile"):
            pub.main()
        revoke.assert_called_once_with(PROJECTS["7"], APP)

    @patch("publish_governance.contract", return_value=CONFIG)
    @patch("publish_governance.inventory", return_value=PROJECTS)
    @patch("publish_governance.inspect_project", return_value=[])
    @patch("publish_governance.pages", return_value=[])
    def test_missing_profile_does_not_stop_publication(self, pages, inspect, inventory, contract):
        self.assertEqual(pub.main(), 0)
        self.assertEqual([call.args[0]["id"] for call in inspect.call_args_list], [7, 8])

    @patch("publish_governance.pages")
    @patch("publish_governance.publish")
    def test_removed_profile_withdraws_only_our_existing_check(self, publish, pages):
        pages.side_effect = [[PR], [run(CHECKS[0], 9)], [PR], [run(CHECKS[0])]]
        pub.revoke_unmapped(PROJECT, APP)
        publish.assert_not_called()
        pub.revoke_unmapped(PROJECT, APP)
        self.assertEqual(publish.call_args.args[1:5], (HEAD, CHECKS[0], False, APP))

    @patch("reconcile_governance.contract", return_value=CONFIG)
    @patch("reconcile_governance.targets", return_value=PROJECTS)
    @patch("reconcile_governance.reconcile")
    def test_missing_profile_keeps_verification_incomplete(self, reconcile, targets, contract):
        self.assertEqual(admin.main(), 1)
        self.assertEqual([(call.args[0]["id"], call.args[-1]) for call in reconcile.call_args_list],
                         [(7, False), (7, True), (8, True)])
