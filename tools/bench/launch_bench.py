"""How long PLAY takes, step by step, and how long the game takes to show its window.

    python tools/bench/launch_bench.py --game D:\\Octowow --work D:\\tmp\\lb          # EqUpdater's own part; safe any time
    python tools/bench/launch_bench.py --game D:\\Octowow --live WoW.exe --runs 10    # starts and closes the game

The first form copies the files PLAY touches into ``--work``, runs the real ``_launch_game`` against the copy with the
process start stubbed out, and reports median and 95th percentile per step. Nothing in the game folder is written.

``--live`` starts the named file from the game folder, times until a game window is visible, closes that game, and
repeats. It refuses to run while any WoW.exe is open. For a cold start, reboot and use ``--runs 1``. "Login screen
ready" cannot be seen from outside the game: time it by eye or with a screen recording.
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import statistics
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)


def p95(values):
    s = sorted(values)
    return s[max(0, math.ceil(0.95 * len(s)) - 1)]


def row(name, values):
    print(f"  {name:<34} median {statistics.median(values):9.1f} ms   p95 {p95(values):9.1f} ms")


def prepare(game, work):
    client = os.path.join(work, "client")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(os.path.join(client, "Data"))
    for name in os.listdir(game):
        src = os.path.join(game, name)
        if os.path.isfile(src) and (os.path.splitext(name)[1].lower() in (".exe", ".dll", ".txt", ".bat", ".wtf", ".ini")
                                    and os.path.getsize(src) < 64 << 20):
            shutil.copy2(src, os.path.join(client, name))
    return client


def overhead(args):
    client = prepare(args.game, args.work)
    for var in ("LOCALAPPDATA", "APPDATA", "XDG_DATA_HOME"):
        os.environ[var] = os.path.join(args.work, "home", var.lower())
        os.makedirs(os.environ[var], exist_ok=True)
    from equpdater import config, diagnostics, platforms
    from equpdater.core import display_compat, launch_ops, ops_host

    config.update_config(lambda c: (c.__setitem__("out_dir", client),
                                    c.__setitem__("launch_default", args.target),
                                    c.__setitem__("tweaks", {"alwaysAutoLoot": True, "largeAddress": True})))
    times: dict = {}

    def timed(owner, name, label=None, replace=None):
        fn = replace or getattr(owner, name)

        def wrapper(*a, **kw):
            t = time.perf_counter()
            try:
                return fn(*a, **kw)
            finally:
                times.setdefault(label or name, []).append((time.perf_counter() - t) * 1000)
        setattr(owner, name, wrapper)

    class Proc:
        pid = 0

        def poll(self):
            return 0

    for name in ("reconcile_dlls_txt", "enforce_autoloot", "enforce_memory_patch", "enforce_autodismount",
                 "get_client_version"):
        if hasattr(launch_ops, name):
            timed(launch_ops, name)
    if hasattr(launch_ops, "clientupdate_service"):
        timed(launch_ops.clientupdate_service, "launch_block", "client update check")
    timed(diagnostics, "begin_baseline", "launch record: process list")
    timed(diagnostics, "preflight", "launch record: preflight")
    timed(display_compat, "ensure", "display / monitor check")
    timed(platforms, "launch_plan", "launch plan")
    timed(platforms, "spawn_detached", "process start (stubbed)", replace=lambda *a, **kw: Proc())

    class Settings(dict):
        def set(self, key, value):
            self[key] = value

    host = ops_host.OpsHost(Settings(game_dir=client), schedule=lambda ms, fn=None, *a: None)
    host._diag_watch = lambda *a: None
    host._after_game_starts = lambda *a: None
    for _ in range(args.runs):
        t = time.perf_counter()
        host._launch_game()
        times.setdefault("TOTAL _launch_game", []).append((time.perf_counter() - t) * 1000)
    if "process start (stubbed)" not in times:
        print("The launch stopped before the process start: see the log above.")
        return 1
    print(f"EqUpdater's part of PLAY, {args.runs} runs, target {args.target}:")
    for name, values in times.items():
        row(name, values)
    shutil.rmtree(args.work, ignore_errors=True)
    return 0


def game_pids():
    out = subprocess.run(["tasklist", "/fi", "imagename eq WoW.exe", "/fo", "csv", "/nh"], capture_output=True,
                         text=True).stdout
    return {int(line.split('","')[1]) for line in out.splitlines() if line.startswith('"WoW.exe"')}


def window_visible(pid):
    import ctypes
    from ctypes import wintypes
    user32, found = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            cls = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, cls, 64)
            if cls.value.startswith("GxWindowClass"):
                found.append(hwnd)
        return True
    user32.EnumWindows(each, 0)
    return bool(found)


def live(args):
    if os.name != "nt":
        print("--live needs Windows.")
        return 1
    if game_pids():
        print("A WoW.exe is already running. Close it first; this never closes a game it did not start.")
        return 1
    exe = os.path.join(args.game, args.live)
    argv = ["cmd", "/c", exe] if exe.lower().endswith((".bat", ".cmd")) else [exe]
    windows = []
    for i in range(args.runs):
        t = time.perf_counter()
        subprocess.Popen(argv, cwd=args.game)
        pid = None
        while time.perf_counter() - t < 120:
            for candidate in game_pids():
                if window_visible(candidate):
                    pid = candidate
            if pid:
                break
            time.sleep(0.02)
        if not pid:
            print("No game window within 120 s (a dialog may be waiting).")
            return 1
        windows.append((time.perf_counter() - t) * 1000)
        print(f"  run {i + 1}: window after {windows[-1]:.0f} ms")
        time.sleep(args.settle)
        subprocess.run(["taskkill", "/pid", str(pid), "/f"], capture_output=True)
        time.sleep(args.settle)
    row(f"{args.live}: start to window", windows)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game", required=True)
    ap.add_argument("--work", default=os.path.join(ROOT, "build", "launch-bench"))
    ap.add_argument("--target", default="VanillaFixes.exe", help="what PLAY starts in the stubbed run")
    ap.add_argument("--live", help="start this file for real and time the window")
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--settle", type=float, default=3.0)
    args = ap.parse_args()
    return live(args) if args.live else overhead(args)


if __name__ == "__main__":
    sys.exit(main())
