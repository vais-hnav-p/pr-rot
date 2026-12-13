"""HTTP layer: GitHub REST client and offline fixture client."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path


class ApiError(Exception):
    """Raised when a GitHub API request fails."""


class GitHubClient:
    """Thin wrapper over the GitHub REST API (urllib only)."""

    def __init__(self, token: str, base_url: str = "https://api.github.com"):
        self._token = token
        self._base = base_url.rstrip("/")

    def _request(self, method: str, path: str, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(
            f"{self._base}{path}",
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self._token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "pr-rot",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        try:
            with urllib.request.urlopen(req) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            raise ApiError(f"{method} {path} -> HTTP {exc.code}: {exc.reason}") from exc
        except urllib.error.URLError as exc:
            raise ApiError(f"{method} {path} -> {exc.reason}") from exc

    def list_pulls(self, repo: str):
        return self._request("GET", f"/repos/{repo}/pulls?state=open&per_page=100")

    def list_reviews(self, repo: str, number: int):
        return self._request("GET", f"/repos/{repo}/pulls/{number}/reviews?per_page=100")

    def list_comments(self, repo: str, number: int):
        return self._request("GET", f"/repos/{repo}/issues/{number}/comments?per_page=100")

    def post_comment(self, repo: str, number: int, body: str):
        return self._request(
            "POST", f"/repos/{repo}/issues/{number}/comments", {"body": body}
        )


class FixtureClient:
    """Offline client reading pulls/reviews/comments JSON from a directory.

    Layout: DIR/pulls.json, DIR/reviews/{n}.json, DIR/comments/{n}.json.
    Timestamps may be '-Nd' (N days before scan time) for stable fixtures.
    """

    def __init__(self, root: str):
        self._root = Path(root)
        self.posted: list[tuple[int, str]] = []

    def _load(self, rel: str):
        path = self._root / rel
        if not path.exists():
            return []
        return json.loads(path.read_text(encoding="utf-8"))

    def list_pulls(self, repo: str):
        pulls = self._load("pulls.json")
        if not isinstance(pulls, list):
            raise ApiError(f"fixture {self._root / 'pulls.json'} must be a JSON array")
        return pulls

    def list_reviews(self, repo: str, number: int):
        return self._load(f"reviews/{number}.json")

    def list_comments(self, repo: str, number: int):
        return self._load(f"comments/{number}.json")

    def post_comment(self, repo: str, number: int, body: str):
        # Offline mode: record only, nothing is sent anywhere.
        self.posted.append((number, body))
