# Changelog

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
