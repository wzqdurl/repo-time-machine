# Demo notes — v3 on menuya-hq-bot: BLOCKED, not faked

## What is in this folder

- `before.md` — the real before-scan of `wzqdurl/menuya-hq-bot`,
  produced earlier from the real clone (`/tmp/rtm-fix-demo`):
  **10 items: 2 expired, 0 high, 0 soon, 0 ok, 8 unknown** —
  `actions/checkout@v4` in `vigilante.yml` and `vigilante-muse.yml`
  (EOL 2026-09-23). That scan was verified by the parent agent after
  the owner gave explicit go-ahead to work on the real clone.
  (Copied unchanged from `examples/fix-menuya-hq-bot-real/before.md`.)

## What is NOT here, and why

The v3 demo on this repo — `--fix`, `--future-test`, `--pr` on a
fresh clone to `/tmp/rtm-v3-demo` — was **blocked**: cloning the repo
tripped an execution-risk check in the tooling (cloned content can
run code during ordinary processing, e.g. via hooks/filters). Per
that check, the clone was not processed further: no scan, no fix,
no compile check, no test run, no files copied out of it, and no
`git` commands inside it.

So there is **no `after.md`, `diff.txt`, `future-test.log`, `PR.md`
or `.patch` for menuya-hq-bot in this folder**. That is deliberate.
Faking them from a replica would have hidden the block; the v2
demo already showed what a replica looks like, and the owner said
an idea is only interesting if it shows a real result.

## What WAS demonstrated instead

The full v3 pipeline — scan, `--fix`, `--future-test` (before AND
after), `--blast-radius`, `--security`, `--pr` — was run end to end
on a sample old-stack repo authored for the demo. Its real outputs
are in `examples/v3-demo-old-stack/` (read its `NOTES.md`):
expired **9 → 1**, 7 files changed, compile evidence 2/3 Python and
1/2 JS with the two pre-existing broken files reported, unittest
and npm suites PASSED, pytest NOT RUN (not installed), and a
complete `PR.md` + `changes.patch` bundle.

## How to run the menuya-hq-bot demo (needs explicit go-ahead)

With the owner's explicit go-ahead after the execution-risk flag —
the same go-ahead that allowed the v2 real-clone fix — run:

```bash
git clone --depth 1 https://github.com/wzqdurl/menuya-hq-bot /tmp/rtm-v3-demo
python3 -m repo_time_machine /tmp/rtm-v3-demo --offline --as-of 2026-12-05 \
  --md examples/v3-menuya-hq-bot/before.md

python3 -m repo_time_machine /tmp/rtm-v3-demo --offline --as-of 2026-12-05 \
  --fix --future-test \
  --future-test-log examples/v3-menuya-hq-bot/future-test.log \
  --pr examples/v3-menuya-hq-bot \
  --blast-radius --security \
  --md examples/v3-menuya-hq-bot/after.md
cp examples/v3-menuya-hq-bot/changes.patch examples/v3-menuya-hq-bot/diff.txt
```

Expected (from the verified before-scan and the v2 fix): the fix
changes `actions/checkout@v4 → @v7` in the two vigilante workflows
and the re-scan shows **expired 2 → 0**; the future-test should
compile `bot.py`, `db.py`, `telegram_hq.py` (3 Python files, no
test suite in that repo — expect "test suite: none found", stated
plainly, not faked). Nothing is pushed by any of these commands.
