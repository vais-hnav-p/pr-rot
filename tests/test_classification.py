"""Classification tests: classes, precedence, day boundaries, fixture set."""

import unittest
from pathlib import Path

from pr_rot.scan import classify

from helpers import NOW, comment, pull, review

FIXTURES = Path(__file__).parent / "fixtures"


def cls(pull_data, reviews=None, comments=None, stale=3, review_stale=2):
    return classify(pull_data, reviews or [], comments or [], NOW, stale, review_stale)


class ClassificationTests(unittest.TestCase):
    def test_fresh_when_young_and_silent(self):
        self.assertEqual(cls(pull(1, 1.0)).state_class, "fresh")

    def test_rotting_when_older_than_stale_days_and_silent(self):
        self.assertEqual(cls(pull(1, 3.01)).state_class, "rotting")

    def test_rotting_boundary_exactly_stale_days_is_not_rotting(self):
        # Exactly N days is not "more than N days" -> not rotting.
        self.assertEqual(cls(pull(1, 3.0)).state_class, "fresh")

    def test_rotting_not_triggered_by_old_comment(self):
        # Any comment counts as activity, however old.
        got = cls(pull(1, 10.0), comments=[comment(9.0)])
        self.assertEqual(got.state_class, "stale-discussion")

    def test_awaiting_review_with_requested_reviewer_and_no_review(self):
        got = cls(pull(1, 1.0, reviewers=["bob"]))
        self.assertEqual(got.state_class, "awaiting-review")

    def test_awaiting_review_when_last_review_older_than_threshold(self):
        got = cls(pull(1, 5.0, reviewers=["bob"]),
                  reviews=[review("APPROVED", 2.01)])
        self.assertEqual(got.state_class, "awaiting-review")

    def test_review_boundary_exactly_threshold_is_not_stale(self):
        got = cls(pull(1, 5.0, reviewers=["bob"]),
                  reviews=[review("APPROVED", 2.0)])
        self.assertEqual(got.state_class, "fresh")

    def test_rotting_takes_precedence_over_awaiting_review(self):
        got = cls(pull(1, 10.0, reviewers=["bob"]))
        self.assertEqual(got.state_class, "rotting")

    def test_stale_discussion_when_last_comment_older_than_threshold(self):
        got = cls(pull(1, 5.0), comments=[comment(4.0)])
        self.assertEqual(got.state_class, "stale-discussion")

    def test_comment_boundary_exactly_threshold_is_not_stale(self):
        got = cls(pull(1, 5.0), comments=[comment(2.0)])
        self.assertEqual(got.state_class, "fresh")

    def test_fresh_when_reviewed_recently(self):
        got = cls(pull(1, 10.0, reviewers=["carol"]),
                  reviews=[review("APPROVED", 1.0)])
        self.assertEqual(got.state_class, "fresh")

    def test_finding_fields(self):
        got = cls(pull(7, 1.0, reviewers=["alice", "bob"], title="Hello"))
        self.assertEqual(got.number, 7)
        self.assertEqual(got.title, "Hello")
        self.assertEqual(got.url, "https://github.com/example/demo/pull/7")
        self.assertEqual(got.reviewers, ["alice", "bob"])
        self.assertEqual(got.age_days, 1.0)


class FixtureSetTests(unittest.TestCase):
    """The shipped fixture set must classify exactly as documented."""

    def test_fixture_pulls_classify_as_expected(self):
        from pr_rot.client import FixtureClient

        client = FixtureClient(str(FIXTURES))
        got = {}
        for pull_data in client.list_pulls("example/demo"):
            number = pull_data["number"]
            got[number] = cls(
                pull_data,
                client.list_reviews("example/demo", number),
                client.list_comments("example/demo", number),
            ).state_class
        self.assertEqual(got, {
            1: "rotting",
            2: "awaiting-review",
            3: "stale-discussion",
            4: "fresh",
            5: "fresh",
        })


if __name__ == "__main__":
    unittest.main()
