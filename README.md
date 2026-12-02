# Evidence from the Linux Qt segfault hunt (2026-12-01)

Not a code branch. It keeps the logs of the diagnostic runs for the intermittent Linux crash in
`test_friend_rows_and_dialogs_render_in_every_skin` (exit code -11 in CI, seen on PR #10, #12 and #13 runs; each passed on re-run).

`qt-crash-hunt-logs.tar.gz`: 22 full-suite runs on Ubuntu 22.04 under xvfb, same Python 3.12 / PySide6 as CI.
* round 1: 6 runs under gdb (commit d779683); round 2: 6 runs under gdb (3454ded)
* round 3: 10 runs at normal speed with `ulimit -c unlimited` and a core pattern, gdb read afterwards (e4c188e)
* `qt-crash-hunt.final.yml`: the workflow that produced them

Result: 22 of 22 runs passed (1755 to 1757 tests each, 98 skipped), no SIGSEGV, no core file. Nothing was captured, so the crash is
unresolved. See docs/v3/QT_CRASH.md on feat/equpdater-3.0.
