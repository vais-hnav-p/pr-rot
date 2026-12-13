"""CLI entry point: python -m pr_rot scan ..."""

from __future__ import annotations

import argparse
import os
import sys

from pr_rot.client import FixtureClient, GitHubClient
from pr_rot.scan import run_scan


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pr-rot",
        description="Flag aging pull requests and nudge reviewers before they rot.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="scan open PRs and classify them")
    scan.add_argument("--repo", required=True, help="repository as owner/name")
    scan.add_argument("--token", default=os.environ.get("GITHUB_TOKEN")
                      or os.environ.get("GH_TOKEN"),
                      help="GitHub token (defaults to $GITHUB_TOKEN / $GH_TOKEN)")
    scan.add_argument("--stale-days", type=int, default=3,
                      help="days of silence before a PR counts as rotting (default: 3)")
    scan.add_argument("--review-stale-days", type=int, default=2,
                      help="days before review/comment activity counts as stale (default: 2)")
    scan.add_argument("--json", action="store_true", help="print findings as a JSON array")
    scan.add_argument("--comment", action="store_true", help="post a nudge comment")
    scan.add_argument("--dry-run", action="store_true", help="report comments, post none")
    scan.add_argument("--fixture", metavar="DIR",
                      help="load pulls/reviews/comments from DIR instead of the API")
    return parser


def main(argv=None, *, client=None, now=None) -> int:
    args = build_parser().parse_args(argv)
    if "/" not in args.repo or any(not part for part in args.repo.split("/")):
        print("pr-rot: --repo must be owner/name", file=sys.stderr)
        return 2
    if client is None:
        if args.fixture:
            client = FixtureClient(args.fixture)
        elif not args.token:
            print("pr-rot: --token (or $GITHUB_TOKEN) is required without --fixture",
                  file=sys.stderr)
            return 2
        else:
            client = GitHubClient(args.token)
    return run_scan(args, client, now)


if __name__ == "__main__":
    sys.exit(main())
