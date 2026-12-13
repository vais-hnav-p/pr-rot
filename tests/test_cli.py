"""CLI tests: JSON shape, exit codes, comment dedupe, dry-run, usage errors."""

import io
import json
import os
import unittest
from contextlib import redirect_stdout
from unittest import mock

from pr_rot.__main__ import main
from pr_rot.scan import MARKER

from helpers import NOW, FakeClient, comment, pull


def run(argv, client):
    """Run main() with a fake client, returning (exit_code, stdout)."""
    out = io.StringIO()
    with redirect_stdout(out):
        code = main(argv, client=client, now=NOW)
    return code, out.getvalue()


class ExitCodeTests(unittest.TestCase):
    def test_exit_0_when_all_fresh(self):
        client = FakeClient([pull(1, 1.0), pull(2, 0.5)])
        code, _ = run(["scan", "--repo", "a/b", "--token", "t"], client)
        self.assertEqual(code, 0)

    def test_exit_1_when_rotting_present(self):
        client = FakeClient([pull(1, 10.0)])
        code, _ = run(["scan", "--repo", "a/b", "--token", "t"], client)
        self.assertEqual(code, 1)

    def test_exit_1_when_only_awaiting_review(self):
        client = FakeClient([pull(1, 1.0, reviewers=["bob"])])
        code, _ = run(["scan", "--repo", "a/b", "--token", "t"], client)
        self.assertEqual(code, 1)

    def test_exit_0_when_only_stale_discussion(self):
        client = FakeClient([pull(1, 9.0)], comments={1: [comment(4.0)]})
        code, _ = run(["scan", "--repo", "a/b", "--token", "t"], client)
        self.assertEqual(code, 0)

    def test_exit_2_on_api_error(self):
        code, _ = run(["scan", "--repo", "a/b", "--token", "t"],
                      FakeClient([], fail=True))
        self.assertEqual(code, 2)

    def test_exit_2_on_bad_repo(self):
        code, _ = run(["scan", "--repo", "not-a-repo", "--token", "t"],
                      FakeClient([]))
        self.assertEqual(code, 2)

    def test_exit_2_on_missing_token(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "", "GH_TOKEN": ""}):
            with redirect_stdout(out):
                # client=None forces the real client-build path; an empty token
                # must fail before any request is made.
                code = main(["scan", "--repo", "a/b"], now=NOW)
        self.assertEqual(code, 2)

    def test_usage_error_exits_2(self):
        with self.assertRaises(SystemExit) as ctx:
            main(["scan"])  # missing required --repo
        self.assertEqual(ctx.exception.code, 2)


class JsonOutputTests(unittest.TestCase):
    def test_json_shape(self):
        client = FakeClient([pull(7, 4.0, reviewers=["alice"], title="Hello")])
        code, out = run(["scan", "--repo", "a/b", "--token", "t", "--json"], client)
        findings = json.loads(out)
        self.assertIsInstance(findings, list)
        self.assertEqual(len(findings), 1)
        entry = findings[0]
        self.assertEqual(
            set(entry), {"number", "state_class", "age_days", "title", "url", "reviewers"}
        )
        self.assertEqual(entry["number"], 7)
        self.assertEqual(entry["state_class"], "rotting")
        self.assertEqual(entry["age_days"], 4.0)
        self.assertEqual(entry["reviewers"], ["alice"])
        self.assertEqual(code, 1)

    def test_json_is_pure_even_when_commenting(self):
        client = FakeClient([pull(1, 10.0, reviewers=["alice"])])
        code, out = run(
            ["scan", "--repo", "a/b", "--token", "t", "--json", "--comment"], client
        )
        findings = json.loads(out)  # raises if notes leaked into stdout
        self.assertEqual(len(findings), 1)
        self.assertEqual(len(client.posted), 1)
        self.assertEqual(code, 1)


class CommentTests(unittest.TestCase):
    def test_comment_tags_reviewers_and_carries_marker(self):
        client = FakeClient([pull(1, 10.0, reviewers=["alice"])])
        run(["scan", "--repo", "a/b", "--token", "t", "--comment"], client)
        self.assertEqual(len(client.posted), 1)
        number, body = client.posted[0]
        self.assertEqual(number, 1)
        self.assertIn(MARKER, body)
        self.assertIn("@alice", body)

    def test_existing_marker_blocks_second_comment(self):
        client = FakeClient(
            [pull(1, 10.0, reviewers=["alice"])],
            comments={1: [comment(0.1, body=f"ping\n{MARKER}")]},
        )
        run(["scan", "--repo", "a/b", "--token", "t", "--comment"], client)
        self.assertEqual(client.posted, [])

    def test_fresh_prs_never_commented(self):
        client = FakeClient([pull(1, 1.0)])  # young, no requested reviewers
        run(["scan", "--repo", "a/b", "--token", "t", "--comment"], client)
        self.assertEqual(client.posted, [])

    def test_dry_run_posts_nothing(self):
        client = FakeClient([pull(1, 10.0, reviewers=["alice"])])
        code, _ = run(
            ["scan", "--repo", "a/b", "--token", "t", "--comment", "--dry-run"], client
        )
        self.assertEqual(client.posted, [])
        self.assertEqual(code, 1)

    def test_at_most_one_comment_per_pr_per_run(self):
        client = FakeClient([pull(1, 10.0, reviewers=["alice"])])
        run(["scan", "--repo", "a/b", "--token", "t", "--comment"], client)
        self.assertEqual(len(client.posted), 1)


if __name__ == "__main__":
    unittest.main()
