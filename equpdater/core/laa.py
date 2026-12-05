"""The 4GB Memory Patch: the Large Address Aware flag in WoW.exe's PE header. Qt-free, no side effects but the one write.

WoW 1.12 is a 32-bit program. Without ``IMAGE_FILE_LARGE_ADDRESS_AWARE`` (0x0020 in the COFF *Characteristics*) Windows gives
it 2 GB of address space; with it, 4 GB on 64-bit Windows (Wine and Proton behave the same). The flag is two bytes in the
header and nothing else in the file changes.

EqUpdater has always written this flag as part of ``tweaks.patch_exe`` (the official launcher does the same). This module
makes it a visible setting with a verifiable state:

=====================  ==================================================================================
state                  meaning
=====================  ==================================================================================
``applied``            the flag is set in WoW.exe and EqUpdater set it (the clean base lacks it)
``upstream``           the clean game file already has the flag: nothing for EqUpdater to do, never removed
``not_applied``        the flag is not set (the setting is off, or the next patch will set it)
``unsupported``        not a 32-bit Windows program EqUpdater can read (damaged, truncated, 64-bit)
``failed``             the last attempt could not write or could not verify the header
=====================  ==================================================================================

Only a read of the actual header says ``applied``.
"""

from __future__ import annotations

import os
import struct

LAA = 0x0020                       # IMAGE_FILE_LARGE_ADDRESS_AWARE
MACHINE_I386 = 0x014C
OPT_PE32 = 0x010B

APPLIED, UPSTREAM, NOT_APPLIED, UNSUPPORTED, FAILED = "applied", "upstream", "not_applied", "unsupported", "failed"
LABELS = {
    APPLIED: "Applied",
    UPSTREAM: "Already enabled by upstream",
    NOT_APPLIED: "Not applied",
    UNSUPPORTED: "Unsupported",
    FAILED: "Failed",
}


class NotAPE(ValueError):
    """The bytes are not a 32-bit Windows program whose header can be changed safely."""


def flags_offset(buf) -> int:
    """Where the 2-byte Characteristics field is, after checking this really is a 32-bit PE file. Raises NotAPE."""
    if len(buf) < 0x40 or bytes(buf[:2]) != b"MZ":
        raise NotAPE("not a Windows program (no MZ header)")
    pe = struct.unpack_from("<I", buf, 0x3C)[0]
    if pe < 0x40 or pe + 0x1A > len(buf):
        raise NotAPE("the PE header is outside the file")
    if bytes(buf[pe:pe + 4]) != b"PE\0\0":
        raise NotAPE("no PE signature")
    machine = struct.unpack_from("<H", buf, pe + 4)[0]
    if machine != MACHINE_I386:
        raise NotAPE(f"not a 32-bit x86 program (machine 0x{machine:04x})")
    opt_size = struct.unpack_from("<H", buf, pe + 20)[0]
    if opt_size < 2 or pe + 24 + 2 > len(buf):
        raise NotAPE("no optional header")
    if struct.unpack_from("<H", buf, pe + 24)[0] != OPT_PE32:
        raise NotAPE("not a PE32 (32-bit) image")
    return pe + 22


def has_flag(buf) -> bool:
    """Is the flag set in these bytes? Raises NotAPE."""
    return bool(struct.unpack_from("<H", buf, flags_offset(buf))[0] & LAA)


def with_flag(buf, on: bool) -> bytes:
    """A copy of ``buf`` with only the flag changed. Raises NotAPE."""
    off = flags_offset(buf)
    out = bytearray(buf)
    cur = struct.unpack_from("<H", out, off)[0]
    struct.pack_into("<H", out, off, (cur | LAA) if on else (cur & ~LAA & 0xFFFF))
    return bytes(out)


def _read_head(path: str, n: int = 4096) -> bytes:
    with open(path, "rb") as f:
        return f.read(n)


def state(exe: str, base: bytes | None = None, failed: str = "") -> str:
    """The state of the file on disk. ``base`` is the clean game file (the cached pristine copy) when there is one:
    it tells EqUpdater's flag from the game's own. ``failed`` (a recorded error) wins only when the header does not
    already show the flag."""
    try:
        now = has_flag(_read_head(exe))
    except OSError:
        return FAILED if failed else UNSUPPORTED
    except NotAPE:
        return UNSUPPORTED
    if base is not None:
        try:
            if has_flag(base[:4096]):
                return UPSTREAM if now else NOT_APPLIED          # the base has it: if the file lost it, it is not applied
        except NotAPE:
            pass
    if now:
        return APPLIED
    return FAILED if failed else NOT_APPLIED


def enforce(exe: str, wanted: bool, base: bytes | None, locked) -> str:
    """Make the header say what the setting says, changing nothing else, and return what happened (a short sentence, or "").

    * wanted and the flag is missing: set it (atomic: a temporary copy, checked, swapped in).
    * not wanted and the flag is set: remove it only when the clean base proves EqUpdater put it there; with no base
      or a base that has it, the flag is upstream's and stays.
    * the game running (``locked()`` true): nothing is written.
    Never raises for a missing or unreadable file."""
    try:
        with open(exe, "rb") as f:
            data = f.read()
        now = has_flag(data)
    except (OSError, NotAPE) as exc:
        return f"4GB Memory Patch: not changed ({exc})."
    upstream = False
    if base is not None:
        try:
            upstream = has_flag(base[:4096])
        except NotAPE:
            upstream = False
    if wanted == now:
        return ""
    if not wanted and (upstream or base is None):
        return ""                                                 # upstream's flag, or unknown origin: never removed
    if locked():
        return "4GB Memory Patch: WoW.exe does not match the setting and is in use, so it was left as it is."
    new = with_flag(data, wanted)
    tmp = exe + ".eqtmp"
    try:
        with open(tmp, "wb") as f:
            f.write(new)
            f.flush()
            os.fsync(f.fileno())
        if os.path.getsize(tmp) != len(data) or has_flag(_read_head(tmp)) != wanted:
            raise OSError("the new file did not verify")
        os.replace(tmp, exe)
        if has_flag(_read_head(exe)) != wanted:
            raise OSError("the header was not updated")
    except (OSError, NotAPE) as exc:
        return f"4GB Memory Patch: could not be {'applied' if wanted else 'removed'} ({exc}); WoW.exe was left as it was."
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return f"4GB Memory Patch: {'applied' if wanted else 'removed'}."
