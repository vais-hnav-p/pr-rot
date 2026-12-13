"""Shared fixtures/helpers for the pr-rot test suite (no network ever)."""

from datetime import datetime, timedelta, timezone

from pr_rot.client import ApiError

NOW = datetime(2026, 6, 15, 12, 0, 0, tzinfo=timezone.utc)


def ts(days_ago: float) -> str:
    return (NOW - timedelta(days=days_ago)).isoformat()


def pull(number: int, age_days: float, reviewers=(), title: str = "A PR") -> dict:
    return {
        "number": number,
        "state": "open",
        "title": title,
        "html_url": f"https://github.com/example/demo/pull/{number}",
        "created_at": ts(age_days),
        "requested_reviewers": [{"login": r} for r in reviewers],
    }


def review(state: str, submitted_days_ago: float) -> dict:
    return {"state": state, "submitted_at": ts(submitted_days_ago),
            "user": {"login": "someone"}}


def comment(created_days_ago: float, body: str = "A comment") -> dict:
    return {"created_at": ts(created_days_ago), "body": body,
            "user": {"login": "someone"}}


class FakeClient:
    """In-memory stand-in for GitHubClient / FixtureClient."""

    def __init__(self, pulls, reviews=None, comments=None, fail=False):
        self.pulls = pulls
        self.reviews = reviews or {}
        self.comments = comments or {}
        self.posted = []
        self.fail = fail

    def list_pulls(self, repo):
        if self.fail:
            raise ApiError("simulated API failure")
        return self.pulls

    def list_reviews(self, repo, number):
        return self.reviews.get(number, [])

    def list_comments(self, repo, number):
        return self.comments.get(number, [])

    def post_comment(self, repo, number, body):
        self.posted.append((number, body))
