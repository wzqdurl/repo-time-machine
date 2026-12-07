# Sources for the embedded EOL table

All dates below were verified on **2026-12-05**. If a date in
`repo_time_machine/eol.py` disagrees with one of these sources,
the source wins — open an issue or a PR.

## Node.js

- Source: https://endoflife.date/api/nodejs.json (fetched 2026-12-05)
- Cross-check: https://nodejs.org/en/about/previous-releases
- Dates used:
  - Node 14 — EOL 2023-04-30
  - Node 16 — EOL 2023-09-11
  - Node 18 — EOL 2025-04-30
  - Node 20 — EOL 2026-04-30
  - Node 21 — EOL 2024-06-01 (non-LTS)
  - Node 22 — EOL 2027-04-30
  - Node 23 — EOL 2025-06-01 (non-LTS)
  - Node 24 — EOL 2028-04-30
  - Node 25 — EOL 2026-06-01 (non-LTS)
  - Node 26 — EOL 2029-04-30

## Python

- Source: https://endoflife.date/api/python.json (fetched 2026-12-05)
- Cross-check: https://devguide.python.org/versions/ (PEP dates)
- Dates used:
  - Python 3.8 — EOL 2024-10-07 (PEP 569)
  - Python 3.9 — EOL 2025-10-31 (PEP 596)
  - Python 3.10 — EOL 2026-10-01 (PEP 619)
  - Python 3.11 — EOL 2027-10-31 (PEP 664)
  - Python 3.12 — EOL 2028-10-31 (PEP 693)
  - Python 3.13 — EOL 2029-10-31 (PEP 719)
  - Python 3.14 — EOL 2030-10-31 (PEP 745)
  - Python 3.15 — EOL 2031-10-31 (PEP 790)

## Go

- Source: https://endoflife.date/api/go.json (fetched 2026-12-05)
- Cross-check: https://go.dev/doc/devel/release (Go supports only the
  two most recent major releases)
- Dates used:
  - Go 1.21 — EOL 2024-08-13
  - Go 1.22 — EOL 2025-02-11
  - Go 1.23 — EOL 2025-08-12
  - Go 1.24 — EOL 2026-02-10
  - Go 1.25 — EOL 2026-08-19
  - Go 1.26 / 1.27 — still supported; no fixed EOL date (EOL is the
    next Go release). Marked "unknown — verify" in the sense of
    "no fixed date", with the Go support policy noted.


## Ruby

- Source: https://endoflife.date/api/ruby.json (fetched 2026-12-07)
- Cross-check: https://www.ruby-lang.org/en/downloads/branches/ (Ruby is
  supported for 3 years + 3 months after release)
- Dates used:
  - Ruby 2.7 — EOL 2023-03-31
  - Ruby 3.0 — EOL 2024-04-23
  - Ruby 3.1 — EOL 2025-03-26
  - Ruby 3.2 — EOL 2026-03-31
  - Ruby 3.3 — EOL 2027-03-31
  - Ruby 3.4 — EOL 2028-03-31
  - Ruby 4.0 — EOL 2029-03-31

## Ubuntu (base images and runners)

- Source: https://endoflife.date/api/ubuntu.json (fetched 2026-12-05)
- Cross-check: https://ubuntu.com/about/release-cycle (Canonical)
- Dates used are end of **standard support** (not Ubuntu Pro ESM):
  - Ubuntu 20.04 LTS — EOL 2025-05-31 (ESM to 2030-04-23)
  - Ubuntu 22.04 LTS — EOL 2027-06-01 (ESM to 2032-04-21)
  - Ubuntu 24.04 LTS — EOL 2029-05-31 (ESM to 2034-04-25)
  - Ubuntu 26.04 LTS — EOL 2031-05-29 (ESM to 2036-04-23)

## GitHub Actions and runners

- Sources:
  - https://github.blog/changelog/2023-09-22-github-actions-transitioning-from-node-16-to-node-20/
  - https://github.blog/changelog/2024-03-07-github-actions-all-actions-will-run-on-node20-instead-of-node16-by-default/
  - https://www.versyka.com/github-actions-deprecations (retirement table, checked 2026-12-05)
  - Upstream releases, verified 2026-12-05 via
    `api.github.com/repos/actions/{checkout,setup-node,setup-python,setup-go,cache,upload-artifact}/releases`
    and via `action.yml` at the pinned tag for the runtime check.
- Dates used (runtime removals from GitHub-hosted runners):
  - Node 12 actions (e.g. `actions/checkout@v2`, `actions/setup-node@v1/v2`) — removed 2023-08-14
  - Node 16 actions (e.g. `actions/checkout@v3`, `actions/setup-node@v3`, `actions/setup-python@v3/v4`, `actions/setup-go@v4`, `actions/cache@v3`) — removed 2024-11-12
  - Node 20 actions (e.g. `actions/checkout@v4`, `actions/setup-node@v4`, `actions/setup-python@v5`, `actions/setup-go@v5`, `actions/upload-artifact@v4`) — Node 20 removed from runners 2026-09-23. The Node 20 runtime of `setup-python@v5`, `setup-go@v5` and `upload-artifact@v4` was confirmed by reading each action's `action.yml` (`using: 'node20'`) at the v5/v4 tag; `setup-python@v4` and `cache@v3` read `using: 'node16'`.
  - `ubuntu-22.04` runner image — retires 2027-04-17
- Verified current majors (the `--fix` targets — nothing else is
  auto-fixed):
  - `actions/checkout` — v7 (v5.0.0 2025-08-11, v6.0.0 2025-11-20, v7.0.0 2026-06-18, v7.0.1 2026-07-20; runs on Node 24)
  - `actions/setup-node` — v7 (v5.0.0 2025-09-04, v6.0.0 2025-10-14, v7.0.0 2026-07-14, v7.1.0 2026-10-08, v7.2.0 2026-12-02; runs on Node 24)
  - `actions/setup-python` — v7 (v6.0.0 2025-09-04, v7.0.0 2026-07-20, v7.1.0 2026-10-22; runs on Node 24)
  - `actions/setup-go` — v7 (v6.0.0 2025-09-04, v7.0.0 2026-07-16, v7.1.0 2026-11-17; runs on Node 24)
  - `actions/cache` — v6 (v6.0.0 2026-06-23, v6.1.0 2026-06-26; runs on Node 24)
  - `actions/upload-artifact` — v7 (v7.0.2 2026-10-07; runs on Node 24)
- Note on v7: all four `actions/*` majors moved to v7 in July 2026
  as an ESM migration (checkout v7.0.0 2026-06-18; setup-node v7.0.0
  2026-07-14; setup-python v7.0.0 and setup-go v7.0.0 2026-07-20 /
  2026-07-16). v7 also blocks fork-PR checkouts under
  `pull_request_target` / `workflow_run` for checkout — the fix
  only rewrites the `uses:` pin; if a workflow uses one of those
  triggers, review it before merging the fix.
- Deliberately NOT recorded: a "latest" claim for any other action
  (e.g. `actions/download-artifact` — v8 exists but its runtime
  was not verified here, so it is never auto-fixed).

## Security — what expired items actually risk

These are the only security claims the tool states, and the only
sources it cites for them:

- **No security patches after end of life.** That is what
  end-of-life means: the vendor stops shipping fixes, including
  security fixes, for that version. Sources: the lifecycle pages
  above — https://endoflife.date, https://nodejs.org/en/about/previous-releases,
  https://devguide.python.org/versions/, https://go.dev/doc/devel/release,
  https://ubuntu.com/about/release-cycle.
- **Actions on a removed Node runtime.** GitHub removed Node 16
  actions from runners 2024-11-12 and Node 20 actions 2026-09-23:
  https://github.blog/changelog/2023-09-22-github-actions-transitioning-from-node-16-to-node-20/
  and https://github.blog/changelog/2024-03-07-github-actions-all-actions-will-run-on-node20-instead-of-node16-by-default/
- **pull_request_target / workflow_run + old checkout.**
  https://github.blog/changelog/2026-06-18-safer-pull_request_target-defaults-for-github-actions-checkout/
  — GitHub made safer `pull_request_target` defaults; checkout v7
  blocks fork-PR checkouts under `pull_request_target` and
  `workflow_run`, and the same refusal was backported to v4/v5/v6
  in July 2026 (see the checkout releases: v6.1.0, v5.1.0, v4.4.0
  notes at https://github.com/actions/checkout/releases).
  The tool only flags what it can verify from the workflow file
  itself: the trigger name and the checkout major pinned there.

## Live refresh

At runtime the tool tries `https://endoflife.date/api/{nodejs,python,go,ubuntu,ruby,oracle-jdk,dotnetcore,postgresql,mysql,redis,nginx}.json`
with a 5-second timeout. Any failure falls back silently to this
embedded table. `--offline` skips the fetch.

## OSV.dev — real vulnerabilities (v6)

- Source: https://api.osv.dev/v1/querybatch (batched, POST) and
  https://api.osv.dev/v1/vulns/{id} (full record: severity,
  summary, affected ranges, fixed version). Free, no key.
  Verified live 2026-12-07: lodash 4.17.20 → CVE-2020-8203 family
  (fixed 4.17.21), express 4.17.1 → CVE-2024-43796 (fixed 4.20.0)
  and CVE-2024-29041 (fixed 4.19.2), urllib3 1.26.5 → 14 unique
  CVEs (worst CVE-2025-66471, fixed 2.6.0).
- Important: querybatch returns minimal vuln objects (id +
  modified only) — severity, summary and fixed version come from
  the `/v1/vulns/{id}` detail fetch. The batch already filters by
  version server-side, so a returned vuln affects the queried
  version even when ranges are omitted.
- Severity: the database label when OSV publishes one
  (`database_specific.severity`: CRITICAL/HIGH/MODERATE/LOW),
  otherwise a CVSS v3 base score computed from the published vector
  (standard CVSS 3.1 formula). CVSS v4 vectors are shown but not
  scored. Some ecosystems (notably Go advisories) publish no
  severity at all — those CVEs are labelled unknown, never given a
  made-up rating.

## Java (Oracle JDK)

- Source: https://endoflife.date/api/oracle-jdk.json (fetched 2026-12-07)
- Dates used:
  - Java 8 — EOL 2022-03-31
  - Java 11 — EOL 2023-09-30
  - Java 17 — EOL 2026-09-30 (LTS)
  - Java 21 — EOL 2028-09-30 (LTS)
  - Java 23 — EOL 2025-03-18 (non-LTS)
  - Java 24 — EOL 2025-09-16 (non-LTS)
  - Java 25 — EOL 2030-09-30 (LTS)

## .NET

- Source: https://endoflife.date/api/dotnetcore.json (fetched 2026-12-07)
- Dates used:
  - .NET 5 — EOL 2022-05-10
  - .NET 6 — EOL 2024-11-12 (LTS)
  - .NET 7 — EOL 2024-05-14
  - .NET 8 — EOL 2026-11-10 (LTS)
  - .NET 9 — EOL 2026-11-10
  - .NET 10 — EOL 2028-11-14 (LTS)

## PostgreSQL

- Source: https://endoflife.date/api/postgresql.json (fetched 2026-12-07)
- Dates used:
  - PostgreSQL 12 — EOL 2024-11-21
  - PostgreSQL 13 — EOL 2025-11-13
  - PostgreSQL 14 — EOL 2026-11-12
  - PostgreSQL 15 — EOL 2027-11-11
  - PostgreSQL 16 — EOL 2028-11-09
  - PostgreSQL 17 — EOL 2029-11-08
  - PostgreSQL 18 — EOL 2030-11-14
  - PostgreSQL 19 — EOL 2031-11-19

## MySQL

- Source: https://endoflife.date/api/mysql.json (fetched 2026-12-07)
- Dates used:
  - MySQL 8.0 — EOL 2026-04-30
  - MySQL 8.4 — EOL 2032-04-30 (LTS)

## Redis

- Source: https://endoflife.date/api/redis.json (fetched 2026-12-07)
- Dates used:
  - Redis 6.2 — EOL 2027-04-01
  - Redis 7.0 — EOL 2024-07-29
  - Redis 7.2 — EOL 2029-12-01
  - Redis 7.4 — EOL 2029-12-01
  - Redis 8.0 — EOL 2026-12-01
  - Redis 8.2 — EOL 2030-09-01

## nginx

- Source: https://endoflife.date/api/nginx.json (fetched 2026-12-07)
- Dates used (stable branches only):
  - nginx 1.24 — EOL 2024-04-23
  - nginx 1.26 — EOL 2025-04-23
  - nginx 1.28 — EOL 2026-04-14
- Mainline releases (1.25, 1.27, 1.29) are superseded by the next
  release and are not listed as stable cycles — they come back as
  unknown, not guessed.
