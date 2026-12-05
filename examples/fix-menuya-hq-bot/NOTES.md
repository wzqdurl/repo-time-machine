# Demo notes — fix on menuya-hq-bot (read this before trusting the files)

## What is in this folder

- `before.md` — scan of the REAL clone (`/tmp/rtm-fix-demo`, shallow
  clone of `https://github.com/wzqdurl/menuya-hq-bot`), run 2026-12-05
  with `--offline --as-of 2026-12-05`. 10 items: 2 expired, 8 unknown.
- `before-replica.md` — scan of the replica described below.
  `diff before.md before-replica.md` shows exactly ONE differing
  line: the target label (`/tmp/rtm-fix-demo` vs `/tmp/rtm-replica`).
  The replica reproduces the real scan exactly.
- `diff.txt` — the exact unified diff from `--dry-run` on the replica.
- `after.md` — re-scan of the replica after `--fix`.

## Why the diff / after are from a replica, not the real clone

The real clone was made, the before-scan ran, and then the clone
failed an execution-risk check in the tooling: cloned content can
run code during ordinary processing (hooks/filters). After that
flag, the clone was NOT processed any further — no dry-run, no
`--fix`, no git commands inside it, no files copied out of it.
The clone still sits at `/tmp/rtm-fix-demo`, untouched since the
before-scan.

To still show a real result instead of faking one, the diff and
after were produced on a replica (`/tmp/rtm-replica`) built from
the real scan's file list: the same six workflow files
(`vigilante.yml`, `vigilante-muse.yml`, `ping.yml`,
`respaldo-heartbeat.yml`, `respaldo-panel.yml`,
`respaldo-prospeccion.yml`) and the same `requirements.txt`
(`discord.py==2.7.1`, `python-telegram-bot==21.6`), authored from
scratch for the demo. Nothing was copied from the clone into it.

## The result (replica, verified)

- Before: 10 items, 2 expired, 0 high, 0 soon, 0 ok, 8 unknown.
- `--dry-run` printed the diff in `diff.txt` and wrote nothing
  (verified with sha256 checksums before/after).
- `--fix` applied 2 files: `actions/checkout@v4` → `@v7` in
  `vigilante.yml` and `vigilante-muse.yml`. No `v4` left anywhere.
- After: 10 items, 0 expired, 0 high, 0 soon, 0 ok, 10 unknown.
  Expired: **2 → 0**.

## What was left untouched, on purpose

- `discord.py==2.7.1` and `python-telegram-bot==21.6` — individual
  packages have no EOL date tracked, so they are never auto-fixed.
- `runs-on: ubuntu-latest` in all six workflows — no retirement
  date is published for that label, so it is never auto-fixed.
- Nothing else in the repo was modified; `.git` was never touched.

## The "unknown 8 → 10" question

After the fix, the two checkout findings move into the unknown
bucket. That is not a regression: `actions/checkout@v7` is the
current major and has no fixed EOL date to track, so the report
counts it as "no date known" rather than inventing one. The number
that proves the fix is the expired count (2 → 0).

## Still open

Re-run this exact demo on the real clone only with the repo
owner's explicit go-ahead after the execution-risk flag. The
commands are the same ones used for the replica:

```bash
python3 -m repo_time_machine /tmp/rtm-fix-demo --offline --as-of 2026-12-05 --dry-run
python3 -m repo_time_machine /tmp/rtm-fix-demo --offline --as-of 2026-12-05 --fix
```
