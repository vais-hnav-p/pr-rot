# pr-rot

A GitHub Action (and standalone CLI) that flags aging pull requests and nudges
reviewers before they rot.

## Why PRs rot

Pull requests don't die loudly. They die quietly:

- a review is requested, then the reviewer context-switches and never comes back;
- the author answers a question, and the conversation goes silent for a week;
- nobody touched the PR for days, so everyone assumes someone else is handling it.

By the time anyone notices, the branch has drifted from `main`, the context is
gone, and the PR either gets force-closed or merged blind. `pr-rot` scans open
PRs on a schedule, classifies how stale each one is, and (optionally) posts one
friendly nudge comment tagging the requested reviewers - at most once per PR per
run, so it never spams.

## Classification

Each open PR gets exactly one class, checked in this order:

| Class | Meaning |
|---|---|
| `rotting` | open longer than `stale-days` with no review *and* no comment activity |
| `awaiting-review` | has requested reviewers and no review submitted within `review-stale-days` |
| `stale-discussion` | last comment is older than `review-stale-days`, still open |
| `fresh` | everything else |

Thresholds are strict: a PR that is *exactly* `stale-days` old is not rotting.

## CLI usage

Python 3.10+, standard library only - no dependencies.

```bash
python -m pr_rot scan --repo owner/name --token "$GITHUB_TOKEN" \
    [--stale-days 3] [--review-stale-days 2] [--json] [--comment] [--dry-run]
```

| Flag | Default | Description |
|---|---|---|
| `--repo` | required | repository as `owner/name` |
| `--token` | `$GITHUB_TOKEN` / `$GH_TOKEN` | GitHub token (not needed with `--fixture`) |
| `--stale-days` | `3` | days of total silence before a PR is `rotting` |
| `--review-stale-days` | `2` | days before review/comment activity counts as stale |
| `--json` | off | print the findings array to stdout (notes go to stderr) |
| `--comment` | off | post a nudge comment on non-fresh PRs |
| `--dry-run` | off | report what would be posted, post nothing |
| `--fixture` | off | offline mode: load `DIR/pulls.json`, `DIR/reviews/{n}.json`, `DIR/comments/{n}.json` instead of the API |

### Sample output (human)

```
#1 [rotting] Add dark mode (10d) https://github.com/example/demo/pull/1
    reviewers: @alice
#2 [awaiting-review] Fix flaky test (1d) https://github.com/example/demo/pull/2
    reviewers: @bob
5 open PR(s): 1 awaiting-review, 1 fresh, 1 rotting, 1 stale-discussion
```

### Sample output (`--json`)

```json
[
  {"number": 1, "state_class": "rotting", "age_days": 10.0,
   "title": "Add dark mode", "url": "https://github.com/example/demo/pull/1",
   "reviewers": ["alice"]},
  {"number": 4, "state_class": "fresh", "age_days": 1.0,
   "title": "Tweak copy", "url": "https://github.com/example/demo/pull/4",
   "reviewers": []}
]
```

### Exit codes

| Code | Meaning |
|---|---|
| `0` | no rotting or awaiting-review PRs (stale-discussion alone still exits 0) |
| `1` | at least one `rotting` or `awaiting-review` PR found |
| `2` | usage error, missing token, or API failure |

### Offline demo

```bash
python -m pr_rot scan --repo example/demo --fixture tests/fixtures --json
```

Fixture timestamps may be written as `-Nd` (N days before scan time) so sample
data stays meaningful forever.

## Action usage

```yaml
name: pr-rot
on:
  schedule:
    - cron: '0 9 * * *'
  workflow_dispatch:

permissions:
  contents: read
  pull-requests: write

jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - id: pr-rot
        uses: ./            # or: uses: <owner>/pr-rot@v1
        with:
          repo: ${{ github.repository }}
          token: ${{ secrets.GITHUB_TOKEN }}
          stale-days: '3'
          review-stale-days: '2'
          comment: 'true'
      - run: echo "rotting PRs: ${{ steps.pr-rot.outputs.count }}"
```

Inputs: `repo` (required), `token` (required), `stale-days` (default `3`),
`review-stale-days` (default `2`), `comment` (default `false`).
Output: `count` - number of rotting PRs. The step exits non-zero when rotting
or awaiting-review PRs are found (add `continue-on-error: true` if you only
want the report).

Commenting requires a token with `pull-requests: write`; `GITHUB_TOKEN` in a
workflow with the permissions above is enough.

## Development

```bash
python -m unittest discover -s tests -v   # no network, stdlib only
```

## License

MIT � 2026 vais-hnav-p
