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

At runtime the tool tries `https://endoflife.date/api/{nodejs,python,go,ubuntu,ruby,oracle-jdk,dotnetcore,postgresql,mysql,redis,nginx,django,laravel,rails,angular,php}.json`
with a 5-second timeout. Any failure falls back silently to this
embedded table. `--offline` skips the fetch.

## AI model retirements (v7)

All dates verified **2026-12-07**. The tool only dates models whose
shutdown was published; a model with no published shutdown date is
reported as unknown, never guessed. Rolling aliases (`gpt-3.5-turbo`,
`gpt-4`, `gpt-4o`, `gpt-4-turbo`, `gpt-4o-mini`, `claude-instant`,
`text-embedding-ada-002`) have no snapshot shutdown date — the
vendor retires snapshots, not the alias — so they are unknown.

### OpenAI

- Source: https://platform.openai.com/docs/deprecations (lists only
  upcoming shutdowns; read 2026-12-07) and the historical dates
  corroborated by multiple secondary sources (OpenAI changelog,
  provider notices).
- Dates used:
  - `text-davinci-003`, `davinci`, `curie`, `babbage`, `ada`,
    `text-davinci-001`, `text-davinci-002`, `text-davinci-003` —
    EOL 2024-01-04
  - `gpt-3.5-turbo-0301`, `gpt-3.5-turbo-0613`,
    `gpt-3.5-turbo-16k-0613` — EOL 2024-09-13
  - `gpt-3.5-turbo-instruct` — EOL 2024-01-04
  - `gpt-4-0314` — EOL 2026-03-26 (first announced 2024-06-13, then
    extended)
  - `gpt-4-0613`, `gpt-3.5-turbo-0125`, `gpt-4-turbo-2024-04-09` —
    EOL 2026-10-23
  - `gpt-5-2025-08-07`, `gpt-5-mini-2025-08-07`,
    `gpt-5-nano-2025-08-07` — EOL 2026-12-11
  - `tts-1`, `tts-1-hd`, `gpt-4o-mini-tts-2025-03-20` — EOL 2027-01-06
  - `gpt-4o-2024-08-06`, `gpt-4o-2024-11-20`,
    `gpt-4o-mini-2024-07-18`, `gpt-4.1-2025-04-14`,
    `gpt-4.1-mini-2025-04-14` — EOL 2027-01-14
  - `whisper-1` — EOL 2027-02-26

### Anthropic

- Source: https://docs.anthropic.com/en/docs/about-claude/model-deprecations
  (corroborated by Anthropic's changelog, read 2026-12-07).
- Dates used:
  - `claude-instant-1.2` — EOL 2024-11-06
  - `claude-2.0`, `claude-2.1`, `claude-3-sonnet-20240229` —
    EOL 2025-07-21
  - `claude-3-5-sonnet-20240620`, `claude-3-5-sonnet-20241022` —
    EOL 2025-10-28

### Google Gemini

- Source: Gemini API changelog / Google AI for Developers
  deprecation notices (multiple sources, read 2026-12-07).
- Dates used:
  - `gemini-1.5-pro`, `gemini-1.5-flash`, `gemini-1.5-flash-8b` —
    EOL 2025-09-29

## API versions (v7)

- **GitHub API.** Source: GitHub REST API versioning docs
  (https://docs.github.com/en/rest/about-the-rest-api/api-versions).
  Version `2022-11-28` is supported until **2028-03-10**;
  `2026-03-10` is the current version with no end of support
  scheduled. A pinned version header is dated only when GitHub
  publishes a support end; otherwise it is reported as current.
- **Stripe API.** Source: Stripe API changelog / versioning docs
  (https://docs.stripe.com/api/versioning). Stripe publishes **no
  removal date** for API versions — old versions keep working for
  existing integrations (monthly versions, twice-yearly majors;
  current version `2026-11-18.endive` as of the sources). A pinned
  `Stripe-Version` is therefore detected but never dated; the
  finding says "check the changelog", never a made-up date.
- **Not included:** Twilio and SendGrid. No verified retirement
  dates were found for their API versions on 2026-12-07, so they
  are not detected at all — a provider is only added when its
  deprecation is publicly documented.

## Frameworks with a published lifecycle (v7)

- Sources: https://endoflife.date/api/{django,laravel,rails,angular,php}.json
  (fetched 2026-12-07).
- Dates used:
  - Django 3.2 — EOL 2024-04-01; 4.0 — 2023-04-01; 4.1 — 2023-12-01;
    4.2 LTS — 2026-04-07; 5.0 — 2025-04-02; 5.1 — 2025-12-03;
    5.2 LTS — 2028-04-30; 6.0 — 2027-04-30; 6.1 — 2027-12-31
  - Laravel 5.5 — EOL 2020-08-30; 5.8 — 2020-02-26; 6 — 2022-09-06;
    7 — 2021-03-03; 8 — 2023-01-24; 9 — 2024-02-06; 10 — 2025-02-04;
    11 — 2026-03-12; 12 — 2027-02-24; 13 — 2028-03-17
  - Rails 5.0 — EOL 2018-04-09; 5.1 — 2019-08-25; 5.2 — 2022-06-01;
    6.0 — 2023-06-01; 6.1 — 2024-10-01; 7.0 — 2025-04-01;
    7.1 — 2025-10-01; 7.2 — 2026-08-09; 8.0 — 2026-11-07;
    8.1 — 2027-10-10
  - Angular 9 — EOL 2021-08-06; 10 — 2021-12-24; 11 — 2022-05-11;
    12 — 2022-11-12; 13 — 2023-05-04; 14 — 2023-11-18;
    15 — 2024-05-18; 16 — 2024-11-08; 17 — 2025-05-15;
    18 — 2025-11-21; 19 — 2026-05-19; 20 — 2026-11-28;
    21 — 2027-06-30; 22 — 2028-06-30
  - PHP 7.4 — EOL 2022-11-28; 8.0 — 2023-11-26; 8.1 — 2025-12-31;
    8.2 — 2026-12-31; 8.3 — 2027-12-31; 8.4 — 2028-12-31;
    8.5 — 2029-12-31; 8.6 — 2030-12-31
- **React has no EOL** and is deliberately not listed — endoflife.date
  carries no React lifecycle, so dating it would be invented.
- **PHP as a runtime** comes from `composer.json` (`php` requirement),
  not from a framework table; the PHP dates above are the same table.

## Compose services (v7)

Services are detected from `docker-compose.yml` / `.yaml`,
`docker-compose.*.yml`, `compose.yml` / `compose.*.yml`, by parsing
the `services:` block (indentation-based, stdlib only — no YAML
library). Each service's image tag is crossed against the EOL
tables above (PostgreSQL, MySQL, Redis, nginx, and any other image
the Dockerfile tables cover). An image with no tag, or `:latest`,
is reported as **unpinned** — a risk, not a date. A `build:`-only
service has no versioned image to date; the Dockerfile it builds
from is checked separately. A service defined identically in
`compose.yml` and `compose.override.yml` is one finding, with the
extra file listed. An image from a `$VARIABLE` is skipped and
recorded (it cannot be resolved without the environment).

## API scanning rules (v7)

- Only files that *call* an API count: model strings are found in
  `model=` / `model:` assignments, quoted model ids, version
  headers (`Stripe-Version`, `X-GitHub-Api-Version`,
  `Anthropic-Version`), and `.env` files. Test, example, fixture,
  spec and vendored directories are not scanned — mocks would
  drown the signal.
- A string is only a model when it looks like one: a table entry,
  a rolling alias (`gpt-4o`, `gpt-3.5-turbo`, `claude-instant`),
  or a `prefix-digit` id (`gpt-5-2025-08-07`). A function or
  variable name that happens to start with `gpt-` (e.g. `gpt_call`
  in babyagi) is not a model.
- A file that carries the marker `repo-time-machine: no-api-scan`
  is skipped from API scanning and listed as skipped: it is a data
  table of model ids, not usage. The tool's own `apis.py` carries
  it for that reason.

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
