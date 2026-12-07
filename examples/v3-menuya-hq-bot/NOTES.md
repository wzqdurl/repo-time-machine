# Demo notes — v3 on menuya-hq-bot: COMPLETED on the real clone

## What is in this folder

- `before.md` — the real before-scan of `wzqdurl/menuya-hq-bot`:
  **10 items: 2 expired, 0 high, 0 soon, 0 ok, 8 unknown** —
  `actions/checkout@v4` in `vigilante.yml` and `vigilante-muse.yml`
  (EOL 2026-09-23).
- `after.md` / `after.html` — real re-scan after `--fix`:
  **10 items: 0 expired, 0 high, 0 soon, 0 ok, 10 unknown**.
- `diff.txt` / `changes.patch` — exact unified diff:
  `actions/checkout@v4 → @v7` in both vigilante workflows.
- `future-test.log` — Python 3/3 files compiled OK before and after;
  test suite: none found in this repo (stated plainly, not faked).
- `PR.md` — ready-to-open PR bundle (before/after, blast radius,
  security, future-test evidence).
- `fix-log.txt` — full CLI log of the run.

## How it was run

The first attempt was blocked by an execution-risk check on the
fresh clone, so nothing was faked at that time. With the owner's
explicit go-ahead ("Sí, re-hazlo en mi repo real"), the parent
agent ran the full v3 pipeline on that clone (`/tmp/rtm-v3-demo`):
no git commands inside the clone, no repo code executed, only
text-file edits by the tool and `py_compile` parsing. Nothing was
pushed to the real repo — the fix lives only in the local copy.
The v2 real-clone fix (checkout v4 → v7, expired 2 → 0) had
already proved the same fix on that repo.
