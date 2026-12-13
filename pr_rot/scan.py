"""Classification and scan orchestration for pr-rot."""

from __future__ import annotations

import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from pr_rot.client import ApiError

MARKER = "<!-- pr-rot -->"
NUDGEABLE = ("rotting", "awaiting-review", "stale-discussion")
FAILING = ("rotting", "awaiting-review")
DAY = 86400


@dataclass
class Finding:
    number: int
    state_class: str
    age_days: float
    title: str
    url: str
    reviewers: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "number": self.number,
            "state_class": self.state_class,
            "age_days": self.age_days,
            "title": self.title,
            "url": self.url,
            "reviewers": list(self.reviewers),
        }


def parse_ts(value: str, now: datetime) -> datetime:
    """Parse an ISO timestamp; '-Nd' means N days before now (fixture mode)."""
    if value.startswith("-") and value.endswith("d"):
        return now - timedelta(days=float(value[1:-1]))
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def classify(pull, reviews, comments, now, stale_days, review_stale_days) -> Finding:
    age_seconds = max(0.0, (now - parse_ts(pull["created_at"], now)).total_seconds())
    age_days = round(age_seconds / DAY, 1)
    review_times = [parse_ts(r["submitted_at"], now) for r in reviews if r.get("submitted_at")]
    comment_times = [parse_ts(c["created_at"], now) for c in comments if c.get("created_at")]
    last_review = max(review_times) if review_times else None
    last_comment = max(comment_times) if comment_times else None
    requested = [u["login"] for u in pull.get("requested_reviewers") or [] if u.get("login")]
    stale = review_stale_days * DAY

    if age_seconds > stale_days * DAY and not review_times and not comment_times:
        state = "rotting"
    elif requested and (last_review is None or (now - last_review).total_seconds() > stale):
        state = "awaiting-review"
    elif last_comment is not None and (now - last_comment).total_seconds() > stale:
        state = "stale-discussion"
    else:
        state = "fresh"

    return Finding(
        number=pull["number"],
        state_class=state,
        age_days=age_days,
        title=pull.get("title", ""),
        url=pull.get("html_url", ""),
        reviewers=requested,
    )


def nudge_body(finding: Finding) -> str:
    who = " ".join(f"@{r}" for r in finding.reviewers) or "folks"
    reasons = {
        "rotting": "hasn't had any review activity",
        "awaiting-review": "is waiting on a requested review",
        "stale-discussion": "has gone quiet",
    }
    return (
        f"{MARKER}\n\U0001f44b {who} \u2014 this PR {reasons[finding.state_class]} "
        f"({finding.age_days:g} days). Could you take a look when you get a chance? "
        "_Sent by pr-rot._"
    )


def run_scan(args, client, now=None) -> int:
    now = now or datetime.now(timezone.utc)
    notes = sys.stderr if args.json else sys.stdout
    try:
        pulls = client.list_pulls(args.repo)
        findings = []
        for pull in pulls:
            number = pull["number"]
            reviews = client.list_reviews(args.repo, number)
            comments = client.list_comments(args.repo, number)
            findings.append((classify(pull, reviews, comments, now,
                                      args.stale_days, args.review_stale_days), comments))

        for finding, comments in findings:
            if finding.state_class not in NUDGEABLE or not args.comment:
                continue
            if any(MARKER in (c.get("body") or "") for c in comments):
                print(f"#{finding.number}: existing pr-rot comment, skipping", file=notes)
            elif args.dry_run:
                print(f"#{finding.number}: dry-run, would comment", file=notes)
            else:
                client.post_comment(args.repo, finding.number, nudge_body(finding))
                print(f"#{finding.number}: posted nudge", file=notes)
    except ApiError as exc:
        print(f"pr-rot: API error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps([f.to_dict() for f, _ in findings]))
    else:
        for finding, _ in findings:
            print(f"#{finding.number} [{finding.state_class}] {finding.title} "
                  f"({finding.age_days:g}d) {finding.url}")
            if finding.reviewers:
                print("    reviewers: " + ", ".join(f"@{r}" for r in finding.reviewers))
        counts = Counter(f.state_class for f, _ in findings)
        summary = ", ".join(f"{v} {k}" for k, v in sorted(counts.items()))
        print(f"{len(findings)} open PR(s): {summary}")

    return 1 if any(f.state_class in FAILING for f, _ in findings) else 0
