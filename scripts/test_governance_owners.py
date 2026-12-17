"""Owner boundaries for read-only audits, publication, labels and rules."""
import argparse
import json
import os
import unittest
from unittest.mock import Mock, patch

import governance as audit
import publish_governance as publisher
import reconcile_governance as admin
import sync_labels as scope


def project(key, owner=scope.COLLEGE):
    return dict(id=key, node_id=f"R_{key}", owner={"login": owner}, name=f"project-{key}",
                private=True, fork=False, archived=False, disabled=False)


class OwnerTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, GOVERNANCE_OWNER=scope.COLLEGE,
                         GOVERNANCE_REPOSITORY_IDS="7", PILOT_ID="7", APP_ID="42",
                         CI_PROFILES='{"7":{"tests":1}}')
        env.start()
        self.addCleanup(env.stop)

    def test_enrollment_must_be_explicit(self):
        for raw in ("", "*", "07", "7,7", "7,", "7, 8", "-1", "0"):
            with self.subTest(raw=raw), patch.dict(os.environ, GOVERNANCE_REPOSITORY_IDS=raw):
                with self.assertRaises(ValueError):
                    publisher.contract()
        with patch.dict(os.environ, GOVERNANCE_OWNER="unknown"):
            with self.assertRaises(ValueError):
                scope.target_owner()
        with patch.dict(os.environ, PILOT_ID="8"):
            with self.assertRaises(ValueError):
                publisher.contract()

    def test_installation_filters_unenrolled_before_pull_access(self):
        with patch.object(publisher, "pages", return_value=[project(7), project(8)]):
            self.assertEqual(list(publisher.inventory()), ["7"])
        for data in ([project(8)], [project(7, scope.COMPANY)], [project(7), project(7)],
                     [dict(project(7), archived=True)]):
            with patch.object(publisher, "pages", return_value=data), self.assertRaises(ValueError):
                publisher.inventory()

    def test_exact_lookup_for_rules_and_labels(self):
        def get(path):
            return {"user": {"login": scope.OWNER}, "repositories/7": project(7)}[path]

        with patch.object(admin, "api", get), patch.object(admin, "pages") as pages:
            self.assertEqual(admin.targets("7", True), {"7": project(7)})
            pages.assert_not_called()
        with patch.object(scope, "github", lambda _, path: json.dumps(get(path))):
            self.assertEqual(scope.discover(1), {7: f"{scope.COLLEGE}/project-7"})
        for invalid in (project(8), project(7, scope.COMPANY), dict(project(7), fork=True)):
            with self.assertRaises(ValueError):
                scope.repositories(Mock(return_value=invalid), self.fail)

    def test_company_growth_and_personal_floor(self):
        with patch.dict(os.environ, GOVERNANCE_OWNER=scope.COMPANY, GOVERNANCE_REPOSITORY_IDS=""):
            items = [project(7, scope.COMPANY), project(8, scope.COMPANY)]
            org = {"public_repos": 0, "owned_private_repos": 2}
            with self.assertRaises(ValueError):
                scope.repositories(Mock(return_value=org), Mock(return_value=items[:1]))
            with patch.object(admin, "api", side_effect=[{"login": scope.OWNER}, org]), \
                    patch.object(admin, "pages", return_value=items) as pages:
                self.assertEqual(set(admin.targets("7", True)), {"7", "8"})
                pages.assert_called_once_with(f"orgs/{scope.COMPANY}/repos?type=all&sort=full_name")
        with patch.dict(os.environ, clear=True):
            self.assertEqual(scope.target_owner(), scope.OWNER)
            for count, private in ((22, 9), (23, 8)):
                with self.assertRaises(ValueError):
                    scope.require_coverage(range(count), private)

    def test_audit_checks_node_and_redacts_hosted_details(self):
        node = dict(id="R_7", name="project-7", owner={"login": scope.COLLEGE},
                    isPrivate=True, isFork=False, isArchived=False, isDisabled=False,
                    defaultBranchRef=None)
        args = argparse.Namespace(plan=False, app_id=None, details=True)
        with patch.dict(os.environ, GITHUB_ACTIONS="true"):
            for identity in ("R_7", "R_8"):
                replies = [{"login": scope.OWNER}, project(7),
                           {"data": {"node": dict(node, id=identity)}}]
                with patch.object(audit, "github", side_effect=list(map(json.dumps, replies))):
                    if identity == "R_8":
                        with self.assertRaises(ValueError):
                            audit.execute(args)
                    else:
                        result = audit.execute(args)
                        self.assertEqual(result["status"], "unknown")
                        self.assertNotIn("projects", result)
                        self.assertEqual(result["private"], 1)
