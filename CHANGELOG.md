# Changelog

## 0.7.0 — 2026-12-07

- **External APIs in the code** — scans py/js/ts/go/rb source and
  `.env` files for AI model strings and API version headers
  (OpenAI, Anthropic, Google Gemini, GitHub API, Stripe). Each
  finding is dated from a real published shutdown date or reported
  as unknown: retired models are critical in `--security` (a
  retired model does not degrade — requests fail outright) and are
  the first break point in `--mega-audit`. Stripe is detected but
  never dated — Stripe publishes no removal date. Twilio and
  SendGrid are not included: no verified retirement dates were
  found for them, so they are not detected at all.
- **Compose services** — `docker-compose.yml` / `compose.yml`
  (including suffixed and override files) parsed by indentation;
  each service's image is crossed against the EOL tables
  (postgres, redis, mysql, nginx, …). `latest` / unpinned images
  are flagged as an explicit risk; `build:`-only services are
  reported as built-from-source; `$VARIABLE` images are skipped
  and recorded. The same service in `compose.yml` +
  `compose.override.yml` is one finding.
- **Frameworks with a published lifecycle** — Django, Laravel,
  Rails, Angular and PHP, dates verified live against
  endoflife.date 2026-12-07 and cited in `SOURCES.md`. React has
  no EOL and is deliberately not dated. PHP comes from
  `composer.json`; `composer.lock` is not parsed (documented
  limitation).
- **`--fix` never touches API calls or model strings** — only a
  human who understands the call should change it. Documented in
  the README and in every API finding's action.
- **Two real false positives fixed while testing** — `gpt_call`
  (a function name in babyagi) is not a model id (model strings
  must be a table entry, a rolling alias, or a `prefix-digit` id),
  and the tool's own data tables are no longer flagged as usage:
  a file can opt out with the marker
  `repo-time-machine: no-api-scan` (the tool's own `apis.py`
  carries it; skipped files are listed in the report).
- **Verified against real repos** — babyagi (8 OpenAI models, all
  current, no shutdown announced), tiangolo/full-stack-fastapi-template
  (7 compose services: postgres:18 dated 2030-11-14, traefik v3.7
  unknown, 2 unpinned, 2 build-only), and the tool's own repo
  (self-scan clean: 0 expired). Kitchen-sink demo in
  `examples/v7-demo/`: 8 expired, first break the retired
  `gpt-3.5-turbo-0301` (2024-09-13).
- Tests: 103 → 117, all passing (fixtures only, no network in tests).

## 0.6.0 — 2026-12-07

- **Real vulnerabilities via OSV.dev** — every dependency with an
  exact pinned or locked version is checked against
  `https://api.osv.dev/v1/querybatch` (free, no key, batched, cached
  7 days in `~/.cache/repo-time-machine/osv.json`). Each open CVE
  comes with CVE/GHSA id, severity (database label, or a CVSS v3
  base score computed from the published vector), and the version
  that fixes it. Same CVE returned twice (GHSA + PYSEC records) is
  deduped; a 40-hex commit hash is never reported as a fix version.
  Batch failure falls back to one query per package; a network
  failure never breaks the scan. `--offline` skips it. Ranges are
  never treated as versions.
- **Lockfiles** — `package-lock.json`, `Pipfile.lock`,
  `poetry.lock`, `Gemfile.lock`, `go.sum` resolve exact installed
  versions, including transitive dependencies (a `go.sum` `/go.mod`
  hash line is not a version — fixed). Manifest ranges stay
  "not pinned, cannot check".
- **Six more EOL ecosystems** — Java (Oracle JDK), .NET,
  PostgreSQL, MySQL, Redis, nginx (stable branches only), dates
  verified live against endoflife.date 2026-12-07 and cited in
  `SOURCES.md`. Detected from Dockerfiles, compose files, `pom.xml`,
  `.java-version`.
- **Mega audit fed by real CVEs** — the failure probability now
  weighs open CVEs (+0.04 critical, +0.02 high, +0.005 medium,
  +0.005 unrated). Fixed a real bug found while testing: the audit
  read the CVE total from the wrong key (`vulns_total` vs `total`)
  and reported 0 open CVEs. Also fixed the cost line printing
  "Nonex" when there is nothing dated to migrate.
- **Verified against real repos** — express, flask, gin, axios
  (cloned 2026-12-07), online + offline, `--fix --dry-run`,
  `--json`, `--security`, `--mega-audit`: no crashes, no tracebacks.
  Real results: gin 36 packages checked, 8 open CVEs; axios 500
  checked (144 capped), 1 CVE; express 8 checked, 1 CVE (hbs
  4.4.0 → CVE-2021-32822, no fix published); flask 0 checked — all
  6 dependencies are ranges, reported honestly. Kitchen-sink demo
  in `examples/v6-demo/`: 7 expired, 20 unique CVEs.
- Tests: 83 → 103, all passing (OSV with mocked responses, no
  network in tests).

## 0.5.0 — 2026-12-07

- **Mega audit (`--mega-audit`)** — projects the repo +1/+2/+3/+5 years
  as if it were in production and simulates users and load. For every
  risk it answers "this breaks in X days" (real EOL date) and "this
  breaks at Y users / Z rps" (load threshold derived from the
  simulation parameters), plus the first break point of the whole
  system. Break thresholds: runtimes at `users0 · (rps_capacity/rps0)`,
  CI at `users0 · (ci_capacity/builds0)`; dates from inverting the
  growth curve. Four personas (new user, power user, integrator,
  admin) with failed requests/day and impact; security windows in
  unpatched days; saturation points for traffic/storage/CI; migrate
  on-time vs late cost in hours and dollars; assumptions section
  labelling every number as real data, projection or model.
  Deterministic with `--mega-seed` (default 42). Full reports with
  `--mega-md` / `--mega-json`. Items with no known EOL are listed as
  "cannot project", never guessed. Example reports in
  `examples/v5-mega-audit/` (old-stack demo + self-audit).
- Tests: 70 → 83, all passing.

## 0.4.0 — 2026-12-07

- **Ruby detection** — fifth ecosystem: `.ruby-version`, the `ruby "..."`
  line in a `Gemfile`, and `FROM ruby:*` in a Dockerfile. Dates from
  endoflife.date, verified 2026-12-07 and cited in `SOURCES.md`
  (3.1 ended 2025-03-26; 3.2 ends 2026-03-31; 3.3 ends 2027-03-31;
  3.4 ends 2028-03-31; 4.0 ends 2029-03-31). Gems are listed, never
  dated. Ruby is detected but never auto-fixed (a major jump in a
  Gemfile can break an app).
- **`--json` report** — machine-readable output for CI: every finding
  with EOL date, days left and risk, plus a `summary` block and the
  migration order. Respects `--fix` (reports the after-fix state).
  Example gate: fail the build when `summary.expired > 0`.
- **CI** — `.github/workflows/tests.yml` runs the suite on Python
  3.11/3.12/3.13 on every push and PR, and dogfoods the tool on its
  own repo (the build fails if the repo itself has expired items).
  The workflow pins only the verified current majors
  (`actions/checkout@v7`, `actions/setup-python@v7`).
- **README** — badges, `pipx`/`uvx` install, a real 0.4.0 example
  run, and a v4 section.
- Tests: 58 → 70, all passing.

## 0.3.0 — 2026-12-05

- `--future-test`: prove the fix works (compile checks + the repo's
  own test suite, before and after the fix).
- `--pr`: ready-to-open PR bundle (`PR.md` + `changes.patch`).
- `--blast-radius`: where each expired item bites (files and lines).
- `--security`: what the expired items actually risk, citing
  `SOURCES.md`.

## 0.2.0 — 2026-12-05

- `--fix` / `--dry-run`: apply the upgrades the scan reports, then
  re-scan to prove the expired count moved.
- Markdown and HTML reports.

## 0.1.0 — 2026-12-05

- First release: scan a local repo or a GitHub URL and report what
  breaks in the next 1–2 years (Node.js, Python, Go, Ubuntu, base
  images, GitHub Actions, runners), ordered by what breaks first.
  Embedded EOL table with sources in `SOURCES.md`; unknown is never
  guessed.
