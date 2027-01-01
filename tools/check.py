"""Development and CI validation: run the whole test suite and report the
result readably.

    python tools/check.py                 # run, print a short report
    python tools/check.py --log FILE      # also keep the full output there

This is the gate for builds that are handed to other people (``build.py
--release``, CI). It is **not** part of an ordinary install: a user building
EqUpdater for themselves should not be blocked by a GUI or timing test that
behaves differently on their PC.

**Why the suite runs in a child process.** Some failures are not exceptions:
Tcl aborts the whole process when a Tk interpreter is freed on the wrong
thread, with no traceback at all. In a child process started with
``-X faulthandler``, the parent survives that, knows which test was running
(the verbose output names each test before it runs), and can show the stack
of every thread at the moment of the crash.

**A run that hangs says where.** A test waiting on something that never
comes -- a dialog nobody answers on a CI display -- used to run into the CI
job's own time limit, which cancels the job and keeps no log. The child now
gives up after ``--hang-after`` seconds by itself: faulthandler prints every
thread's stack and exits, and the report names the test that was running.

On success it prints one line. On failure it prints each failing test's name,
exception and traceback -- not the whole run -- and says where the full log is.

Exit status: 0 when every test passed, 1 otherwise.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_REPORT_LINES = 250

_RESULT = re.compile(r"^(?P<test>\S+ \([\w.]+\)) \.\.\. ")
_OUTCOME = re.compile(r"\.\.\. (ok|FAIL|ERROR|skipped.*|expected failure|"
                      r"unexpected success)\s*$")


#: Seconds before one test module is called hung. The slowest takes a few minutes on a CI machine.
HANG_AFTER = 900


def modules(shard: tuple[int, int] = (1, 1)) -> list:
    """The test modules of this shard: part ``i`` of ``n``, every n-th module by name."""
    found = sorted(name[:-3] for name in os.listdir(os.path.join(ROOT, "tests"))
                   if name.startswith("test") and name.endswith(".py"))
    index, count = shard
    return found[index - 1::count]


def run_module(name: str, hang_after: int) -> tuple[int, str]:
    # The app's own crash log and a few tests turn faulthandler off or point it at a file, so a native crash used to end the run with no
    # stack at all. The runner below switches it back on to stderr before every test: the log then names the crashing frame.
    lines = ["import faulthandler, sys, unittest",
             f"faulthandler.dump_traceback_later({int(hang_after)}, exit=True)",
             "class R(unittest.TextTestResult):",
             "    def startTest(self, test):",
             "        faulthandler.enable(file=sys.__stderr__, all_threads=True)",
             "        super().startTest(test)",
             f"unittest.main(module=None, argv=['unittest', '-v', 'tests.{name}'], "
             "testRunner=unittest.TextTestRunner(resultclass=R, verbosity=2))"]
    cmd = [sys.executable, "-X", "faulthandler", "-c", chr(10).join(lines)]
    try:
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              stdin=subprocess.DEVNULL, timeout=hang_after + 60)
    except subprocess.TimeoutExpired as e:
        text = e.stderr or e.stdout or ""
        return -1, (text.decode("utf-8", "replace") if isinstance(text, bytes) else text) + "\nTimeout ("
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def _failure(name: str, code: int, output: str, hang_after: int) -> list:
    """What to show for one module that did not pass."""
    lines = output.splitlines()
    ran = next((i for i, l in enumerate(lines) if l.startswith("Ran ")), None)
    if ran is not None:
        failing = [l for l in lines if l.startswith(("FAIL: ", "ERROR: "))]
        start = next((i for i, l in enumerate(lines) if l.startswith("=" * 20)), ran)
        return [f"{name}: {len(failing)} test(s) failed:"] + ["  " + l for l in failing] + [""] + lines[start:ran]
    # The process died mid-run. The last "test ... " line without an outcome is the test that was running.
    running = None
    for line in lines:
        m = _RESULT.match(line)
        if m:
            running = None if _OUTCOME.search(line) else m.group("test")
    report = [(f"{name}: hung and was stopped after {hang_after} s." if any("Timeout (" in l for l in lines)
               else f"{name}: the test process crashed (exit code {code}).")]
    if running:
        report.append("It was running: " + running)
    start = next((i for i, l in enumerate(lines) if l.startswith(("Fatal Python error", "Current thread", "Thread 0x"))), None)
    return report + ([""] + lines[start:start + 80] if start is not None else lines[-20:])


def run_suite(log_path: str | None = None, hang_after: int = HANG_AFTER,
              shard: tuple[int, int] = (1, 1)) -> tuple[bool, str]:
    """Run the suite, each module in a process of its own; return (passed, short report).

    One process for all of it let what one module left behind break windows tests far later (settings in the environment,
    Qt objects), and no single module showed it."""
    log = None
    if log_path:
        os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
        log = open(log_path, "w", encoding="utf-8")
    ran, report = 0, []
    try:
        for name in modules(shard):
            started = time.monotonic()
            code, output = run_module(name, hang_after)
            count = re.search(r"^Ran (\d+) tests?", output, re.M)
            ran += int(count.group(1)) if count else 0
            empty = count is not None and int(count.group(1)) == 0        # (Python 3.12 exits 5 for a module with no tests)
            passed = empty or (code == 0 and count is not None)
            if log:
                log.write(f"=== {name} ({time.monotonic() - started:.0f} s, exit {code})\n{output}\n")
                log.flush()
            if not passed:
                report += _failure(name, code, output, hang_after) + [""]
    finally:
        if log:
            log.close()
    if not report:
        return True, f"Ran {ran} tests -- all passed"
    if log_path:
        report.insert(0, f"Full log: {log_path}")
    if len(report) > MAX_REPORT_LINES:
        report = report[:MAX_REPORT_LINES] + ["... (%d more lines in the log)" % (len(report) - MAX_REPORT_LINES)]
    return False, "\n".join(report)


def _shard(text: str) -> tuple[int, int]:
    index, count = (int(part) for part in text.split("/"))
    if not 1 <= index <= count:
        raise argparse.ArgumentTypeError("a shard is i/n with 1 <= i <= n")
    return index, count


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--log", help="write the complete test output here")
    ap.add_argument("--hang-after", type=int, default=HANG_AFTER, help="seconds before one module is called hung")
    ap.add_argument("--shard", type=_shard, default=(1, 1), help="run part i of n, as i/n")
    args = ap.parse_args()
    passed, report = run_suite(args.log, args.hang_after, args.shard)
    # A failure's text can hold any character (translations, test data); a
    # console that cannot show one must not turn the report into a crash.
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    print(report)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
