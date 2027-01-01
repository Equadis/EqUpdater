"""Writes a small MPQ (version 1, files stored as they are): the archive the client reads loading-screen textures from."""

from __future__ import annotations

import struct


def _table() -> dict:
    t, seed = {}, 0x100001
    for i in range(256):
        idx = i
        for _ in range(5):
            seed = (seed * 125 + 3) % 0x2AAAAB
            a = (seed & 0xFFFF) << 16
            seed = (seed * 125 + 3) % 0x2AAAAB
            t[idx] = a | (seed & 0xFFFF)
            idx += 0x100
    return t


def _hash(t: dict, name: str, kind: int) -> int:
    s1, s2 = 0x7FED7FED, 0xEEEEEEEE
    for c in name.upper().replace("/", "\\"):
        s1 = (t[(kind << 8) + ord(c)] ^ (s1 + s2)) & 0xFFFFFFFF
        s2 = (ord(c) + s1 + s2 + (s2 << 5) + 3) & 0xFFFFFFFF
    return s1


def _encrypt(t: dict, data: bytes, key: int) -> bytes:
    out, s2 = [], 0xEEEEEEEE
    for (value,) in struct.iter_unpack("<I", data):
        s2 = (s2 + t[0x400 + (key & 0xFF)]) & 0xFFFFFFFF
        out.append((value ^ (key + s2)) & 0xFFFFFFFF)
        key = (((~key << 21) + 0x11111111) | (key >> 11)) & 0xFFFFFFFF
        s2 = (value + s2 + (s2 << 5) + 3) & 0xFFFFFFFF
    return struct.pack("<%dI" % len(out), *out)


def build(files: dict) -> bytes:
    """``{"Interface\\\\x.blp": bytes}`` as one archive."""
    t = _table()
    size = 16
    while size < len(files) * 2:
        size *= 2
    body, blocks = bytearray(), []
    for data in files.values():
        blocks.append((32 + len(body), len(data), len(data), 0x80000000))
        body += data
    slots = [(0xFFFFFFFF, 0xFFFFFFFF, 0xFFFF, 0xFFFF, 0xFFFFFFFF)] * size
    for block, name in enumerate(files):
        i = _hash(t, name, 0) & (size - 1)
        while slots[i][4] != 0xFFFFFFFF:
            i = (i + 1) & (size - 1)
        slots[i] = (_hash(t, name, 1), _hash(t, name, 2), 0, 0, block)
    hashes = _encrypt(t, b"".join(struct.pack("<IIHHI", *s) for s in slots), _hash(t, "(hash table)", 3))
    table = _encrypt(t, b"".join(struct.pack("<IIII", *b) for b in blocks), _hash(t, "(block table)", 3))
    at = 32 + len(body)
    head = struct.pack("<4sIIHHIIII", b"MPQ\x1a", 32, at + len(hashes) + len(table), 0, 3, at, at + len(hashes), size, len(files))
    return b"".join((head, body, hashes, table))
