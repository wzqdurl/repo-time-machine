# repo-time-machine

[![tests](https://github.com/wzqdurl/repo-time-machine/actions/workflows/tests.yml/badge.svg)](https://github.com/wzqdurl/repo-time-machine/actions/workflows/tests.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![No dependencies](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)

Point it at a repo and see **what breaks in the next 1–2 years** — which runtimes, dependencies, base images and GitHub Actions versions go end-of-life, with dates, risk levels, and a migration roadmap ordered by what breaks first.

v2 **fixes** what it reports (`--fix`). v3 **proves the fix works** (`--future-test`: compile + the repo's own test suite, before and after), shows **where each expired item bites** (`--blast-radius`), flags **what it actually risks** (`--security`), and hands you a **ready-to-open PR bundle** (`--pr`). v4 adds **Ruby** detection, a **machine-readable `--json` report for CI**, and **tests that run on every push**. v5 adds the **mega audit** (`--mega-audit`): it takes the repo 1–5 years into the future as if it were in production, simulates users and load, and answers for every risk *"this breaks in X days"* and *"this breaks at Y users / Z rps"* — with the first break point of the whole system.

Real output — a sample repo with Node 18, Python 3.9, Ruby 3.1 and `actions/checkout@v3`, scanned 2026-12-07:

```
$ python3 -m repo_time_machine ./demo-old-stack --offline --as-of 2026-12-07

repo-time-machine 0.4.0 - ./demo-old-stack (as of 2026-12-07)
6 items: 5 expired, 0 high, 0 soon, 0 ok, 1 unknown EOL

Migration order - fix what breaks first:
  1. actions/checkout v3 - EOL 2024-11-12 (755 days ago) [expired] - .github/workflows/ci.yml
  2. Ruby 3.1.0 - EOL 2025-03-26 (621 days ago) [expired] - .ruby-version
  3. Node.js 18 - EOL 2025-04-30 (586 days ago) [expired] - package.json, .nvmrc
  4. Python 3.9 - EOL 2025-10-31 (402 days ago) [expired] - .python-version
```

## Why this is not Dependabot

Dependabot and Renovate react: a new version ships, they open a PR. That is useful, and it is not what this does.

`repo-time-machine` looks **forward**. It answers a different question: *the thing you already run — when does the vendor stop supporting it?* A Node 18 app does not break the day Node 18 goes EOL. It breaks six months later, when a security fix never ships, when a GitHub runner drops the runtime, when a new dependency refuses to install on it. By then the upgrade is an emergency. This tool turns that into a dated list you can plan against, ordered by what breaks first.

It also refuses to guess. If an EOL date is not in the embedded table and cannot be fetched live from [endoflife.date](https://endoflife.date), the item is reported as **unknown — verify**, never as a made-up date.

## What it checks

| Area | Sources |
| --- | --- |
| Node.js | `package.json` engines, `.nvmrc`, `.node-version`, `Dockerfile` `FROM node:*` |
| Python | `pyproject.toml` requires-python, `.python-version`, `Dockerfile` `FROM python:*` |
| Go | `go.mod`, `Dockerfile` `FROM golang:*` |
| Ruby | `.ruby-version`, `Gemfile` `ruby "..."`, `Dockerfile` `FROM ruby:*` |
| Base images | `Dockerfile` `FROM` lines (node, python, golang, ruby, ubuntu; anything else is reported as unknown) |
| GitHub Actions | `.github/workflows/*.yml` — `uses:` pins and `runs-on:` labels |
| Dependencies | `package.json`, `requirements.txt`, `pyproject.toml`, `go.mod`, `Gemfile` — listed with their pinned spec; individual packages have no EOL date tracked, so they are reported as unknown rather than invented |

## Install

No dependencies. Python 3.11+ (uses `tomllib` from the standard library).

```bash
# Run it without installing anything (needs uv)
uvx --from git+https://github.com/wzqdurl/repo-time-machine repo-time-machine ./my-project

# Or install it isolated
pipx install git+https://github.com/wzqdurl/repo-time-machine.git
repo-time-machine ./my-project

# Or clone it and run from source
git clone https://github.com/wzqdurl/repo-time-machine.git
cd repo-time-machine
python3 -m repo_time_machine --help
```

## Quickstart

```bash
# A local checkout
python3 -m repo_time_machine ./my-project --html report.html --md report.md

# A public GitHub repo (cloned shallowly into a temp dir, then deleted)
python3 -m repo_time_machine https://github.com/psf/requests --html report.html

# owner/repo shorthand works too
python3 -m repo_time_machine psf/requests

# Reproducible as-of date, and offline mode (embedded table only)
python3 -m repo_time_machine ./my-project --as-of 2026-12-05 --offline
```

## It doesn't just report — it fixes

An idea is only interesting if it shows a result. So `--fix`
applies the upgrades it reports, in the repo, and then re-scans
to prove the count moved.

```bash
# Safe preview first: prints the exact unified diff, writes nothing.
python3 -m repo_time_machine ./my-project --dry-run

# Apply it: writes the files, prints the diff, re-scans.
python3 -m repo_time_machine ./my-project --fix
```

What it actually changes (only dated items that already broke or
break within 365 days, and only where the target is unambiguous):

| What was pinned | Becomes |
| --- | --- |
| `actions/checkout@v3/v4`, `setup-node@v4`, `setup-python@v4/v5`, `setup-go@v4/v5` | `v7` (verified current major, runs on Node 24) |
| `actions/cache@v3` | `v6` |
| `actions/upload-artifact@v4` | `v7` |
| Node 18 / 20 in `package.json`, `.nvmrc`, `Dockerfile` (together) | Node 24 |
| Python 3.9 / 3.10 in `.python-version`, `pyproject.toml`, `Dockerfile` | Python 3.13 |
| `runs-on: ubuntu-22.04` | `ubuntu-24.04` |

What it never touches: anything with no known EOL date, individual
npm / PyPI / Go / Ruby packages, Go runtimes (1.26 vs 1.27 is ambiguous),
Ruby runtimes (a major-version jump in a Gemfile can break an app, so
Ruby is detected and dated but never auto-fixed), a `requires-python`
range with an upper bound, `.git`, and any file outside the list above.
`--fix` refuses GitHub URLs — clone the repo first, fix the local copy,
review the diff, then push it yourself. Nothing is ever pushed or PR'd
by this tool.

Real result, on `wzqdurl/menuya-hq-bot`
(see [`examples/fix-menuya-hq-bot/`](examples/fix-menuya-hq-bot/) and
its `NOTES.md` — read the notes, they matter):

```
Before: 10 items: 2 expired, 0 high, 0 soon, 0 ok, 8 unknown EOL
$ python3 -m repo_time_machine /tmp/rtm-fix-demo --dry-run
--- a/.github/workflows/vigilante.yml
+++ b/.github/workflows/vigilante.yml
-      - uses: actions/checkout@v4
+      - uses: actions/checkout@v7
--- a/.github/workflows/vigilante-muse.yml
+++ b/.github/workflows/vigilante-muse.yml
-      - uses: actions/checkout@v4
+      - uses: actions/checkout@v7
$ python3 -m repo_time_machine /tmp/rtm-fix-demo --fix
Applied 2 file(s).
Expired: 2 -> 0
```

Honest detail: the `before.md` scan is from the real clone, but
the clone then failed an execution-risk check in the tooling, so
the dry-run / fix / after in that folder were demonstrated on a
replica built from the real scan's file list — `diff before.md
before-replica.md` shows only the target label differs, so the
replica reproduces the real scan exactly. The real clone is
untouched since its before-scan; re-running the fix on it needs
the owner's explicit go-ahead after that flag. Nothing here was
faked: the diff and the after-scan are real outputs of real runs,
on the replica, and the notes say so.

The two `discord.py` / `python-telegram-bot` pins and the
`ubuntu-latest` runners were left untouched — no date is tracked
for them, so the tool says so instead of changing them.

## v3 — it proves the future works

v2 fixed things. v3 proves the fix works, shows where each expired
item bites, flags what it actually risks, and hands you a PR you
can open. Four new functions, all with real output:

### `--future-test` — the headline

After applying `--fix` to a copy, it verifies the future actually
works: it compile-checks every `.py` file (`py_compile` only parses
— it never imports or runs code), syntax-checks every `.js` file
(`node --check`), and runs the repo's own test suite **only if**
test files exist and the runner is already installed (pytest /
unittest / npm test). Nothing is installed, no entrypoint is ever
executed. With `--fix` it runs before AND after, so you see the
comparison. With `--future-test-log` the full log is saved.

```bash
python3 -m repo_time_machine ./my-project --fix --future-test \
  --future-test-log future-test.log
```

### `--pr` — a ready-to-open PR bundle

Writes `PR.md` (title, summary, before/after table, what changed,
blast radius, security, future-test evidence, merge checklist)
plus `changes.patch` (the exact unified diff). Nothing is pushed
and no GitHub API call is made — you review the bundle and open
the PR yourself.

```bash
python3 -m repo_time_machine ./my-project --fix --future-test --pr ./pr-bundle
```

### `--blast-radius` — where it bites

For each expired item, the exact files and lines that reference it
(`actions/checkout@v4` in `vigilante.yml:12`), and how many files
depend on it — e.g. "Node 18 is pinned in 3 files, 3 exact
references". Measured over config/workflow files only, with exact
pin strings, so the numbers are checkable.

### `--security` — what it actually risks

Plain-language flags, only for facts cited in `SOURCES.md`:
expired runtimes get "no security patches after EOL"; expired
actions get "runs on a Node runtime GitHub removed"; and a workflow
using `pull_request_target` / `workflow_run` with an old checkout
gets a CRITICAL flag (checkout v7 blocks fork-PR checkouts there;
GitHub blog 2026-06-18). Anything unsure is "unknown", never a
scare story.

### v3 demo — real result on the old-stack sample

Full pipeline on a sample repo authored for the demo
(`examples/v3-demo-old-stack/`, see its `NOTES.md`):

```
Before: 14 items: 9 expired, 1 high, 0 soon, 0 ok, 4 unknown
Fix applied to 7 files: checkout v3/v4 -> v7, setup-python v4 -> v7,
Node 18 -> 24 (package.json + .nvmrc + Dockerfile),
Python 3.9 -> 3.13, runner ubuntu-22.04 -> ubuntu-24.04
After:  expired 9 -> 1  (the 1 left is Go 1.23 — the tool refuses
to guess between Go 1.26 and 1.27, so it was left untouched)
Blast radius: Node 18 in 3 files, 3 exact references
Security: 1 CRITICAL (pull_request_target + checkout v3)
Future-test: Python 2/3 compiled OK, JS 1/2 OK,
  unittest PASSED, npm PASSED, pytest NOT RUN (not installed)
PR bundle: PR.md + changes.patch, ready to open, nothing pushed
```

The two compile failures are pre-existing broken files in the
sample (`broken.py`, `bad.js`) — reported before and after, not
hidden, and not caused by the fix.

**menuya-hq-bot:** the v3 demo on the real repo was first blocked by an
execution-risk check on the fresh clone, so it was not faked at that
time. With the owner's explicit go-ahead, it was then run for real
on that clone (`examples/v3-menuya-hq-bot/`, no git commands inside
the clone, no repo code executed, only text edits + `py_compile`):
checkout v4 → v7 in both vigilante workflows, **expired 2 → 0**,
blast radius 2 files / 2 references, security HIGH (removed Node
runtime), future-test Python 3/3 compiled OK before and after,
test suite: none found in that repo (stated plainly, not faked),
and a complete `PR.md` + `changes.patch` bundle. Nothing was pushed
to the real repo — the fix lives only in the local copy.

## v4 — Ruby, JSON for CI, and tests on every push

### Ruby detection

Ruby is the fifth ecosystem: `.ruby-version`, the `ruby "..."` line
in a `Gemfile`, and `FROM ruby:*` in a Dockerfile. Dates come from
endoflife.date (verified 2026-12-07, cited in `SOURCES.md`):
Ruby 3.1 ended 2025-03-26, 3.2 ends 2026-03-31, 3.3 ends 2027-03-31,
3.4 ends 2028-03-31, 4.0 ends 2029-03-31. Gems in a `Gemfile` are
listed like npm / PyPI / Go modules — never dated, never guessed.
Ruby is detected and dated but **never auto-fixed**: a Ruby major
jump in a Gemfile can break an app, so `--fix` leaves it alone
and the report tells you the target (Ruby 3.4) instead.

### `--json` — machine-readable reports for CI

```bash
repo-time-machine ./my-project --json report.json
```

Every finding carries its EOL date (ISO, or `null`), `days_left`
(negative = expired, `null` = unknown) and risk level, plus a
`summary` block and the `migration_order`. Gate a build on it:

```bash
repo-time-machine ./my-project --offline --json report.json
python3 -c "import json,sys; d=json.load(open('report.json')); sys.exit(1 if d['summary']['expired'] else 0)"
```

`--json` respects `--fix`: when a fix is applied, the JSON report
describes the after-fix state, like `--md` and `--html` do.

### CI

`.github/workflows/tests.yml` runs the full suite on Python 3.11,
3.12 and 3.13 on every push and pull request — and dogfoods the
tool on its own repo, failing the build if the repo itself has any
expired item. The workflow pins only `actions/checkout@v7` and
`actions/setup-python@v7` (the verified current majors), so the
tool's own CI passes its own scan.

## v5 — mega audit: the repo, years into the future, in production

`--mega-audit` answers the question the plain scan cannot: **when
does this actually break, and at how many users?** It projects the
repo +1, +2, +3 and +5 years using the real EOL table, models it as
a production system (users, traffic, data — all configurable), and
simulates four user personas hitting it. Same seed, same numbers.

```bash
repo-time-machine ./my-project --mega-audit \
  --mega-users 10000 --mega-growth 0.35 --mega-rps 50 \
  --mega-md mega-audit.md --mega-json mega-audit.json
```

Real output, on the old-stack demo (`examples/v5-mega-audit/`):

```
MEGA AUDIT — first break point:
  actions/checkout v3 breaks FIRST — time — on 2024-11-12
  (-755 days, ~-24.8 months), at 10,000 users / 50.0 rps

Break thresholds (time | users):
  actions/checkout v3: already broken (EOL 2024-11-12) |
    load: 100,000 users / 500.0 rps | first: time 2024-11-12
  Ruby 3.1.0: already broken (EOL 2025-03-26) |
    load: 200,000 users / 1000.0 rps | first: time 2025-03-26
  Node.js 18: already broken (EOL 2025-04-30) |
    load: 200,000 users / 1000.0 rps | first: time 2025-04-30
  Python 3.9: already broken (EOL 2025-10-31) |
    load: 200,000 users / 1000.0 rps | first: time 2025-10-31
  GitHub runner ubuntu-22.04: breaks in 131 days (EOL 2027-04-17) |
    load: 100,000 users / 500.0 rps | first: time 2027-04-17

Timeline:
  +1y 2027-12-07: 13,500 users, 67.5 rps, 30.0 GB, 8 expired, fail/req 0.131
  +5y 2031-12-07: 44,840 users, 224.2 rps, 151.9 GB, 8 expired, fail/req 0.131

Cost on time: 74h ($3,700.0) — waiting +5y costs 1133.7h ($56,685.0, 15.32x)
```

Two break dimensions, each with its formula written in the report:

- **Time break (real data):** the EOL / retirement date. No date known
  means the item is listed as *cannot project* — never guessed.
- **Load break (model):** traffic grows with users
  (`rps(t) = rps0 · (1+growth)^t`). A runtime breaks at
  `users0 · (rps_capacity / rps0)` — past the stack's capacity you
  must scale out, and scaling an EOL runtime means running *more*
  unpatched instances. CI breaks at `users0 · (ci_capacity /
  builds_per_day)`, because builds grow with users. The date a user
  count is reached comes from inverting the growth curve.
  Defaults: 10,000 users, +35%/yr, 50 rps, 1,000 rps capacity,
  500 GB storage ceiling, 200 CI builds/day — all overridable with
  `--mega-*` flags.

The full Markdown/JSON report adds: the year-by-year timeline,
saturation points (traffic / storage / CI), security windows in
unpatched days, the four personas (new user, power user, integrator,
admin) with failed requests per day and what each one feels, the
migrate-on-time vs migrate-late cost (hours and dollars, with the
late multiplier and incident model spelled out), a migration plan
ordered by first break, and an **Assumptions** section that labels
every number as real data, projection or model.

## Risk levels

| Risk | Meaning |
| --- | --- |
| `EXPIRED` | EOL date is in the past |
| `HIGH` | EOL within 180 days |
| `SOON` | EOL within 365 days |
| `OK` | EOL more than 365 days away |
| `UNKNOWN` | No EOL date known — verify upstream, do not assume it is safe |

## Example output

See [`examples/`](examples/) for a Markdown and an HTML report generated from real repos. The HTML report is a single self-contained file: inline CSS, no external requests, works offline.

## How the EOL table is maintained

- The embedded table in `repo_time_machine/eol.py` covers Node.js, Python, Go, Ruby and Ubuntu LTS releases, plus dated GitHub Actions / runner retirements and the verified current majors (checkout/setup-node/setup-python/setup-go → v7, cache → v6, upload-artifact → v7 — see [`SOURCES.md`](SOURCES.md) for the release dates).
- Every date was verified against endoflife.date or the vendor's lifecycle page (Node/Python/Go/Ubuntu on 2026-12-05, Ruby on 2026-12-07). Sources are listed in [`SOURCES.md`](SOURCES.md).
- At runtime the tool *tries* a live fetch from `https://endoflife.date/api` (5s timeout). If the network fails, it silently falls back to the embedded table. `--offline` skips the fetch entirely.
- To update the table: re-run the fetch, check the dates against the vendor page, and update `eol.py` + `SOURCES.md` in the same commit. Never add a date without a source.

## Known limitations

- Individual npm / PyPI / Go module / Ruby gem versions have no EOL dates in this tool — they are listed, not dated, and never auto-fixed.
- Go runtimes are never auto-fixed: the target (1.26 vs 1.27) is ambiguous, so `--fix` leaves them alone.
- Ruby runtimes are never auto-fixed: a major-version jump in a Gemfile can break an app, so `--fix` leaves them alone and reports the target instead.
- `--fix` only fixes dated items that already broke or break within 365 days. A `requires-python` range with an upper bound is left alone.
- Current-major actions (e.g. `actions/checkout@v7`) have no fixed EOL date, so after a fix they move into the "unknown" bucket — that bucket means "no date known", not "bad". The number that proves the fix is the expired count (2 → 0 in the demo), not the unknown count.
- Go only supports the two latest releases, so supported Go versions have no fixed EOL date; the tool says so instead of inventing one.
- EOL dates can change (vendors extend support). Re-run before you plan a migration.
- `--future-test` compiles Python files and syntax-checks JS files only — it never executes repo code — but running a repo's own test suite does execute that repo's test files. That is the point of a future-test, and it only ever runs in a disposable local copy, with a timeout, and only when test files exist and the runner is already installed. If no suite exists, or the runner is missing, it says so instead of faking a pass. `unittest` discovery only collects `TestCase` classes; pytest-style plain functions need pytest installed.
- `--blast-radius` measures references in config/workflow files only (package.json, requirements, pyproject, go.mod, Gemfile, Dockerfiles, version files, `.github/workflows`). A bare version number in source code is not counted — that number would be noise.
- `--pr` writes files only. It never pushes, never calls the GitHub API, and never opens a PR by itself.
- `--mega-audit` load thresholds, failure probabilities and costs are
  models built on the parameters you pass (defaults: 10,000 users,
  +35%/yr, 50 rps, 1,000 rps capacity) — not measurements of your
  system. Change the parameters to match your real traffic before
  quoting its numbers; the report's Assumptions section says exactly
  which numbers are real data and which are model.

## Contributing

Issues and PRs welcome. If you add a runtime or a date, cite the source in `SOURCES.md` in the same PR. Run the tests first:

```bash
python3 -m unittest discover -s tests -v
```

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## License

MIT — see [LICENSE](LICENSE).
