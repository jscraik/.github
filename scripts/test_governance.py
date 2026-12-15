"""Offline regression cases for the default branch policy."""

import unittest
from unittest.mock import patch

import governance as g


def project(index):
    return {"id": str(index), "name": f"demo-{index}", "owner": {"login": g.OWNER},
            "isFork": False, "isDisabled": False, "isArchived": False,
            "isPrivate": index < 9, "defaultBranchRef": None}


def page():
    connection = {"totalCount": 23, "nodes": [project(i) for i in range(23)],
                  "pageInfo": {"hasNextPage": False}}
    return {"data": {"viewer": {"login": g.OWNER}, "user": {"repositories": connection}}}


def protected():
    checks = [{"context": c, "integrationId": 44} for c in g.CHECKS]
    rules = [{"type": name.upper(), "parameters": None} for name in g.FLAGS]
    rules.append({"type": "PULL_REQUEST", "parameters": {"requiredReviewThreadResolution": True}})
    rules.append({"type": "REQUIRED_STATUS_CHECKS", "parameters": {
        "strictRequiredStatusChecksPolicy": True, "requiredStatusChecks": checks}})
    return {"name": "trunk", "target": {"oid": "a" * 40}, "branchProtectionRule": None,
            "rules": {"nodes": rules, "pageInfo": {"hasNextPage": False}}}


class GovernanceTests(unittest.TestCase):
    def test_render(self):
        with self.assertRaises(ValueError):
            g.baseline(None)
        proposal = g.baseline(44)
        self.assertEqual(proposal["bypass_actors"], [])
        self.assertEqual(proposal["conditions"]["ref_name"]["include"], ["~DEFAULT_BRANCH"])
        params = proposal["rules"][-1]["parameters"]
        self.assertTrue(params["strict_required_status_checks_policy"])
        self.assertEqual([x["integration_id"] for x in params["required_status_checks"]], [44, 44, 44])
        self.assertEqual(proposal["rules"][-2]["parameters"]["required_approving_review_count"], 0)

    def test_publisher(self):
        repo = dict(project(1), defaultBranchRef=protected())
        self.assertEqual(g.observation(repo, 44)["missing"], [])
        self.assertEqual(g.observation(repo, 45)["missing"], sorted(g.CHECKS))
        self.assertEqual(g.audit([page()], None, False)["status"], "unknown")
        repo["defaultBranchRef"]["rules"]["nodes"][-1]["parameters"]["strictRequiredStatusChecksPolicy"] = False
        self.assertEqual(g.observation(repo, 44)["missing"], sorted(g.CHECKS))

    def test_check_names_cannot_supply_controls(self):
        branch = protected()
        rules = branch["rules"]["nodes"]
        rules[:] = [rule for rule in rules if rule["type"] != "REQUIRED_SIGNATURES"]
        checks = rules[-1]["parameters"]["requiredStatusChecks"]
        checks.append({"context": "required_signatures", "integrationId": 44})
        self.assertNotIn("required_signatures", g.controls(branch, 44))

    def test_classic(self):
        branch = protected()
        branch["rules"]["nodes"] = []
        branch["branchProtectionRule"] = {
            "allowsForcePushes": False, "allowsDeletions": False, "requiresStatusChecks": True,
            "requiresStrictStatusChecks": True, "requiresConversationResolution": True,
            "requiresCommitSignatures": True, "requiresLinearHistory": True,
            "requiresApprovingReviews": True, "requiredStatusChecks": [
                {"context": c, "app": {"databaseId": 44}} for c in g.CHECKS]}
        self.assertEqual(g.observation(dict(project(1), defaultBranchRef=branch), 44)["missing"], [])
        classic = branch["branchProtectionRule"]
        classic["requiresCommitSignatures"] = False
        classic["requiredStatusChecks"].append({"context": "required_signatures", "app": {"databaseId": 44}})
        self.assertNotIn("required_signatures", g.controls(branch, 44))

    def test_missing_metadata(self):
        branch = protected()
        branch["rules"]["pageInfo"]["hasNextPage"] = True
        with self.assertRaises(ValueError):
            g.controls(branch, 44)
        self.assertEqual(g.observation(project(1), 44)["missing"], ["default_branch"])

    def test_discovery(self):
        data = page()
        conn = data["data"]["user"]["repositories"]
        conn["nodes"].append(project(23))
        conn["totalCount"] = 24
        self.assertEqual(g.audit([data], None, False)["active"], 24)
        conn["nodes"][23]["isFork"] = True
        self.assertEqual(g.audit([data], None, False)["active"], 23)
        conn["nodes"][0]["isPrivate"] = False
        with self.assertRaises(ValueError):
            g.audit([data], None, False)

    def test_incomplete(self):
        data = page()
        with self.assertRaises(ValueError):
            g.inventory([data, data])
        with self.assertRaises(ValueError):
            g.inventory([dict(data, errors=["denied"])])
        data["data"]["user"]["repositories"]["pageInfo"]["hasNextPage"] = True
        with self.assertRaises(ValueError):
            g.inventory([data])

    def test_private(self):
        with patch.dict(g.os.environ, GITHUB_ACTIONS="true"):
            with patch.object(g, "github", return_value=g.json.dumps([page()])):
                result = g.execute(g.argparse.Namespace(plan=False, app_id=44, details=True))
        self.assertNotIn("projects", result)
        self.assertEqual(result["drift"], 23)
