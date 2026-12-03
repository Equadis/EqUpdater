# Intermittent Linux Qt crash: cause addressed, still watched

## Update 2026-12-04
CI run 46935347277 (2026-12-02 18:00) crashed with a native backtrace: SIGSEGV in `QCoreApplication::notifyInternal2` called from
`QTimerInfoList::activateTimers`, on the GUI thread, while a test started a new window. A timer fired for an object that had been
destroyed: Python wrappers of the previous test's window were being freed by a later garbage collection. Commit cbadd23 (same day,
20:03) made the test teardown drop them and collect at once (`tests/test_v3_qt.py`). No CI run since has segfaulted. This is test
teardown, not a path the launcher takes. The earlier crashes (in another test) had no stack, so it is not proven they were the same
fault: if one recurs, read `gdb-backtrace.txt`.

## History

The text below was written before that backtrace.

## What was seen
CI's Linux `tests` job ended with `The test process crashed (exit code -11)` while running
`tests.test_v3_social_qt.TestFriendActions.test_friend_rows_and_dialogs_render_in_every_skin` (PR #10 once, PR #12 once, PR #13 once;
each passed on a re-run, so about 3 crashes in roughly 10 Linux runs of the suite on pull-request commits). The test switches through
every skin, opening and closing the add-friend dialog, with fixed pauses. Windows never crashed. The test is unchanged and not skipped.

## Why there was no stack
Exit -11 is a native SIGSEGV. `tools/check.py` starts the suite with `-X faulthandler`, but the suite itself runs code that replaces or
disables faulthandler (`equpdater/core/crashlog.py` `install`/`clean_exit`, `tests/test_v3_beta.py`), so the usual Python stack is not
printed. The CI logs therefore name the test and nothing else.

## What was tried (2026-12-01/02), evidence on branch `archive/qt-crash-hunt`
* 22 full-suite runs on Ubuntu 22.04, xvfb, the same Python 3.12 and PySide6 as CI: 12 under gdb, 10 at normal speed with core dumps
  enabled and gdb read afterwards. **22 of 22 passed (1755 to 1757 tests, 98 skipped), no SIGSEGV, no core file.**
* The same test run alone 12 times on Windows (offscreen): 12 of 12 passed.
* 5 further ordinary CI runs of the `tests` workflow on the debug branch: all passed.
The crashes were seen only on pull-request commits; the hunts ran on push commits. What differs (two workflows running at once on the same
runner type, the merge ref, timing) is not known.

## Reading of the evidence
A timing-dependent fault in Qt Quick's software rendering under xvfb while skins and a popup are torn down and rebuilt (the usual shape of
such crashes), made less likely by gdb's slowdown. This is a hypothesis, not a finding.

## Diagnostic strategy (in place)
1. `.github/workflows/tests.yml` (Linux job) now keeps core files (`ulimit -c unlimited`, a core pattern in `/tmp`), installs gdb, and on a
   failure prints a native backtrace of every thread into `gdb-backtrace.txt`, uploaded with `test-log.txt`. The next natural crash arrives
   with a stack.
2. When one does: find the crashing frame. If it is in Qt Quick's scene graph or a popup, make the test deterministic rather than
   timing-based (wait until the skin has actually applied and the dialog is visible, instead of fixed pumps) and report upstream with the trace.
3. If no crash appears in about 50 ordinary runs, keep it listed here as intermittent and unresolved; do not repeat identical hunts.
