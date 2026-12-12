"""Discord Rich Presence over Discord's local IPC (a named pipe on Windows, a Unix socket on Linux). Standard library only.

Nothing here uses the network, a token, a secret or a Discord sign-in: it talks to the Discord desktop program on this computer,
which shows the activity according to the user's own privacy settings. Every call has a time limit, and every failure is a
``DiscordError`` (or ``OSError``) for the caller to retry later.

A frame is two little-endian 32-bit numbers (opcode, length) followed by that many bytes of JSON.
"""

from __future__ import annotations

import json
import os
import socket
import struct
import sys
import time
import uuid

HANDSHAKE, FRAME, CLOSE, PING, PONG = range(5)
TIMEOUT_S = 3.0
MAX_FRAME = 64 * 1024
#: where a sandboxed Discord puts its socket, under the runtime folder: native, Flatpak (stable, Canary, Vesktop) and Snap
LINUX_SUBDIRS = ("", "app/com.discordapp.Discord", "app/com.discordapp.DiscordCanary", "app/dev.vencord.Vesktop",
                 ".flatpak/dev.vencord.Vesktop/xdg-run", "snap.discord", "snap.discord-canary")


class DiscordError(Exception):
    pass


def endpoints(platform: str | None = None, env=None) -> list:
    """Every place Discord may be listening, in the order tried."""
    platform = platform or sys.platform
    env = os.environ if env is None else env
    if platform == "win32":
        return [rf"\\.\pipe\discord-ipc-{i}" for i in range(10)]
    roots = []
    for value in (env.get("XDG_RUNTIME_DIR"), env.get("TMPDIR"), env.get("TMP"), env.get("TEMP"), "/tmp"):
        if value and value.rstrip("/") not in roots:
            roots.append(value.rstrip("/"))
    return [f"{root}/{sub + '/' if sub else ''}discord-ipc-{i}" for root in roots for sub in LINUX_SUBDIRS for i in range(10)]


class PipeTransport:
    """A Windows named pipe. Reads are only made once the bytes are there, so a silent Discord cannot block for ever."""

    def __init__(self, path: str):
        self._f = open(path, "r+b", buffering=0)

    def send(self, data: bytes) -> None:
        view = memoryview(data)
        while view:
            n = self._f.write(view)
            if not n:
                raise DiscordError("the pipe took no data")
            view = view[n:]

    def _available(self) -> int:
        import ctypes
        import msvcrt
        from ctypes import wintypes
        n = wintypes.DWORD(0)
        handle = wintypes.HANDLE(msvcrt.get_osfhandle(self._f.fileno()))
        if not ctypes.windll.kernel32.PeekNamedPipe(handle, None, 0, None, ctypes.byref(n), None):
            raise DiscordError("the pipe is closed")
        return n.value

    def recv(self, size: int, timeout: float = TIMEOUT_S) -> bytes:
        out, end = b"", time.monotonic() + timeout
        while len(out) < size:
            ready = self._available()
            if ready:
                out += self._f.read(min(ready, size - len(out)))
            elif time.monotonic() >= end:
                raise DiscordError("Discord did not answer")
            else:
                time.sleep(0.02)
        return out

    def close(self) -> None:
        self._f.close()


class SocketTransport:
    def __init__(self, path: str):
        self._s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._s.settimeout(TIMEOUT_S)
        try:
            self._s.connect(path)
        except OSError:
            self._s.close()
            raise

    def send(self, data: bytes) -> None:
        self._s.sendall(data)

    def recv(self, size: int, timeout: float = TIMEOUT_S) -> bytes:
        self._s.settimeout(timeout)
        out = b""
        while len(out) < size:
            part = self._s.recv(size - len(out))
            if not part:
                raise DiscordError("Discord closed the connection")
            out += part
        return out

    def close(self) -> None:
        self._s.close()


def open_transports(paths=None):
    """Every endpoint that can be opened, one after the other (a generator: the next one is only opened when asked for)."""
    kind = PipeTransport if sys.platform == "win32" else SocketTransport
    for path in (endpoints() if paths is None else paths):
        try:
            yield kind(path)
        except OSError:
            continue


def open_transport(paths=None):
    """The first endpoint that opens, or ``DiscordError`` when Discord is not installed or not running."""
    for transport in open_transports(paths):
        return transport
    raise DiscordError("Discord is not running")


def present(platform: str | None = None, env=None, listing=None) -> list:
    """The names of the endpoints that exist right now (for the support report): no connection is made, nothing is sent."""
    platform = platform or sys.platform
    try:
        if platform == "win32":
            names = set(os.listdir("\\\\.\\pipe\\")) if listing is None else set(listing)
            return [f"discord-ipc-{i}" for i in range(10) if f"discord-ipc-{i}" in names]
        return [os.path.basename(p) + (" (" + os.path.dirname(p).rsplit("/", 1)[-1] + ")" if os.path.dirname(p).rsplit("/", 1)[-1] else "")
                for p in endpoints(platform, env) if os.path.exists(p)]
    except OSError:
        return []


class Connection:
    """One handshaken connection. Closing it also removes the activity (Discord ties the activity to the connection)."""

    def __init__(self, client_id: str, transport, pid: int | None = None):
        self.t, self.pid = transport, pid or os.getpid()
        try:
            self._send(HANDSHAKE, {"v": 1, "client_id": client_id})
            op, body = self._read()
            if op != FRAME or body.get("evt") != "READY":
                raise DiscordError(f"Discord refused the connection: {body.get('message') or body.get('code') or op}")
        except Exception:
            self.close()
            raise

    def _send(self, op: int, body: dict) -> None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.t.send(struct.pack("<II", op, len(data)) + data)

    def _read(self) -> tuple:
        op, size = struct.unpack("<II", self.t.recv(8))
        if size > MAX_FRAME:
            raise DiscordError("an oversized answer")
        try:
            body = json.loads(self.t.recv(size).decode("utf-8")) if size else {}
        except ValueError as e:
            raise DiscordError("an unreadable answer") from e
        return op, body if isinstance(body, dict) else {}

    def _await(self, wanted) -> dict:
        for _ in range(20):
            op, body = self._read()
            if op == CLOSE:
                raise DiscordError("Discord closed the connection")
            if op == PING:
                self._send(PONG, body)
            elif wanted(op, body):
                return body
        raise DiscordError("Discord did not answer the request")

    def set_activity(self, activity: dict | None) -> None:
        """Show ``activity``, or remove it with None."""
        nonce = uuid.uuid4().hex
        args = {"pid": self.pid}
        if activity is not None:
            args["activity"] = activity
        self._send(FRAME, {"cmd": "SET_ACTIVITY", "args": args, "nonce": nonce})
        answer = self._await(lambda op, body: op == FRAME and body.get("nonce") == nonce)
        if answer.get("evt") == "ERROR":
            raise DiscordError(f"Discord rejected the activity: {(answer.get('data') or {}).get('message', '')}")

    def ping(self) -> None:
        """Is Discord still there? Raises if not."""
        self._send(PING, {})
        self._await(lambda op, body: op == PONG)

    def close(self) -> None:
        try:
            self.t.close()
        except OSError:
            pass


def connect(client_id: str) -> Connection:
    # offline runs (the test suite, the packaged self-test) never reach a real Discord
    if os.environ.get("EQUPDATER_OFFLINE") or os.environ.get("EQU3_OFFLINE") == "1":
        raise DiscordError("offline")
    # One that opens but does not answer as Discord does (another program's, an old one's) must not hide the next: try each.
    error: Exception = DiscordError("Discord is not running")
    for transport in open_transports():
        try:
            return Connection(client_id, transport)
        except (DiscordError, OSError) as e:
            error = e
    raise error
