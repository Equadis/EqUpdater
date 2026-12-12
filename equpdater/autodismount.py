"""The Auto Dismount setting, as bytes in WoW.exe. No addon.

How the client decides, read from the code (OctoWoW 1.18.1, WoW build 5875): before it sends a cast, the routine at
0x6094f0 checks the spell against the player. One check says "mounted and the spell is not flagged castable while
mounted" (``[spell+0x18] & 0x1000000``, the player's mount display at ``[unit data+0x1fc]``), and then reports
SPELL_FAILED_NOT_MOUNTED, "You are mounted", and sends nothing. Casting a spell took a right-click on the mount's buff
first.

With Auto Dismount on, that error is replaced by ``HOOK_VA`` jumping into a short routine in the unused end of the code
section (CAVE_VA). It reads the player's aura list (48 spell ids at ``[unit data+0xa4]``, the list the buff bar is built
from), looks each spell up in the spell table (``[0xc0d788]``, as the client does) and takes the first whose effects hold
aura type 78, SPELL_AURA_MOUNTED. It cancels that aura with the client's own routine (0x6e7040, the one Lua's
``CancelPlayerBuff`` ends in, which sends CMSG_CANCEL_AURA), and the cast goes on as if the player were on foot: the
cancel reaches the server before the cast does, on the same connection. If no mount aura is found (a flight path, say) the
routine does what the client always did, and reports the error.

It runs inside the client, so no addon can get in front of it, and it covers every way of casting (spell book, action
bars, macros, ``CastSpellByName``): they all end in the same routine.

Profession spells that open a menu (Alchemy, Cooking, First Aid, ...) never reach this check. The cast routine
(0x6e4b60) opens their window and returns before it (the spell's first effect is TRADE_SKILL, 47), so they neither
dismount nor change. Spells flagged castable while mounted are not touched either. Using an item is another path.

Not tested in game by the author of this change: what was checked is every byte against the client, the routine's
logic on a model of the registers and memory it reads, and the rest here."""

from __future__ import annotations

import struct

#: .text is mapped at 0x401000 from file offset 0x1000.
_TEXT_DELTA = 0x400000

#: The client's own routines, as virtual addresses.
_CANCEL_AURA_VA = 0x6e7040           # ecx = spell id; sends CMSG_CANCEL_AURA
_SPELL_TABLE_VA = 0xc0d788           # pointer to the table of spell records, indexed by spell id
_SPELL_MAX_VA = 0xc0d78c             # the highest spell id in it
_RESUME_ERROR_VA = 0x609c8c          # "mov dl, 0x39": report "You are mounted"
_RESUME_CAST_VA = 0x609ca2           # carry on checking the spell, as if on foot

#: The place the error is built, as file offsets, and what the stock client has there: ``mov ecx,[esi]; push 0; push -1``.
HOOK_OFFSET = 0x609c86 - _TEXT_DELTA
_STOCK_HOOK = bytes.fromhex("8b0e6a006aff")

#: What must surround the hook for this to be the build this was written for (0x609c6c to 0x609ca2): the "castable while
#: mounted" test, the read of the mount display, the error call and the return. Anything else, and nothing is patched.
_SIGNATURE_OFFSET = 0x609c6c - _TEXT_DELTA
_SIGNATURE = bytes.fromhex(
    "8b4618a900000001752c8b8f100100008b91fc01000085d27e1c"      # spell flags, castable while mounted?, mount display > 0?
    + "8b0e6a006aff"                                               # the hook
    + "b2396affe86b7d0d0032c05f5e8be55d8be35bc20800")             # dl = NOT_MOUNTED, call the reporter, return
_HOOK_AT = len(_SIGNATURE) - len(bytes.fromhex("b2396affe86b7d0d0032c05f5e8be55d8be35bc20800")) - len(_STOCK_HOOK)

#: Unused space at the end of the code section (zeros in the client): the last 104 bytes before .rdata at 0x7ff000.
CAVE_VA = 0x7fef98
CAVE_OFFSET = CAVE_VA - _TEXT_DELTA
CAVE_SPACE = 0x7ff000 - CAVE_VA

_MOUNTED_AURA = 0x4e                 # SPELL_AURA_MOUNTED, in the spell record's three ApplyAuraName fields
_AURA_NAMES = (0x16c, 0x170, 0x174)  # their offsets in a spell record
_UNIT_DATA = 0x110                   # the unit's data block, in the unit object
_AURA_LIST = 0xa4                    # the 48 aura spell ids, in that block
_AURA_SLOTS = 0x30


def _jump(opcode: int, at_va: int, target_va: int) -> bytes:
    """``jmp``/``call`` rel32 placed at ``at_va``."""
    return bytes([opcode]) + struct.pack("<i", target_va - (at_va + 5))


def build_cave() -> bytes:
    """The routine, as machine code placed at CAVE_VA. Registers on entry are the cast check's own (esi = the spell,
    edi = the player, ebx and ebp = its frame); every one is restored before leaving."""
    code = bytearray()

    def at() -> int:
        return CAVE_VA + len(code)

    code += b"\x60"                                                                  # pushad
    code += b"\x8b\x8f" + struct.pack("<I", _UNIT_DATA)                              # mov ecx,[edi+0x110]
    code += b"\x8d\x99" + struct.pack("<I", _AURA_LIST)                              # lea ebx,[ecx+0xa4]
    code += b"\x31\xff"                                                              # xor edi,edi
    loop = at()
    code += b"\x8b\x0c\xbb"                                                          # mov ecx,[ebx+edi*4]   the aura's spell
    code += b"\x85\xc9"                                                              # test ecx,ecx
    skips = [len(code)]
    code += b"\x7e\x00"                                                              # jle next
    code += b"\x3b\x0d" + struct.pack("<I", _SPELL_MAX_VA)                           # cmp ecx,[highest id]
    skips.append(len(code))
    code += b"\x7f\x00"                                                              # jg next
    code += b"\xa1" + struct.pack("<I", _SPELL_TABLE_VA)                             # mov eax,[spell table]
    code += b"\x8b\x04\x88"                                                          # mov eax,[eax+ecx*4]
    code += b"\x85\xc0"                                                              # test eax,eax
    skips.append(len(code))
    code += b"\x74\x00"                                                              # jz next
    founds = []
    for field in _AURA_NAMES:
        code += b"\x83\xb8" + struct.pack("<I", field) + bytes([_MOUNTED_AURA])      # cmp dword [eax+field],78
        founds.append(len(code))
        code += b"\x74\x00"                                                          # je found
    nxt = len(code)
    code += b"\x47"                                                                  # inc edi
    code += b"\x83\xff" + bytes([_AURA_SLOTS])                                       # cmp edi,0x30
    code += b"\x72" + bytes([(loop - (at() + 2)) & 0xff])                            # jb loop
    code += b"\x61"                                                                  # popad
    code += _STOCK_HOOK                                                              # what the client had here
    code += _jump(0xe9, at(), _RESUME_ERROR_VA)                                     # jmp error
    found = len(code)
    code += _jump(0xe8, at(), _CANCEL_AURA_VA)                                       # call cancel (ecx = the mount)
    code += b"\x61"                                                                  # popad
    code += b"\x8b\x46\x18"                                                          # mov eax,[esi+0x18]  the spell's flags
    code += _jump(0xe9, at(), _RESUME_CAST_VA)                                       # jmp on
    for pos in skips:
        code[pos + 1] = nxt - (pos + 2)
    for pos in founds:
        code[pos + 1] = found - (pos + 2)
    assert len(code) <= CAVE_SPACE, len(code)
    return bytes(code)


_CAVE = build_cave()


def _hook() -> bytes:
    """``jmp cave`` and a nop: six bytes, as the instructions it replaces."""
    return _jump(0xe9, HOOK_OFFSET + _TEXT_DELTA, CAVE_VA) + b"\x90"


def layout_of(data) -> str | None:
    """"stock" (nothing patched), "patched" (this patch is in), or None when the bytes are not those of the client
    build this was written for, or the space it needs is already in use."""
    if len(data) < CAVE_OFFSET + CAVE_SPACE:
        return None
    sig = bytes(data[_SIGNATURE_OFFSET:_SIGNATURE_OFFSET + len(_SIGNATURE)])     # slices only: a WoW.exe is megabytes
    head = _SIGNATURE_OFFSET + _HOOK_AT
    outer = sig[:_HOOK_AT] + sig[_HOOK_AT + len(_STOCK_HOOK):]
    want = _SIGNATURE[:_HOOK_AT] + _SIGNATURE[_HOOK_AT + len(_STOCK_HOOK):]
    if outer != want:
        return None
    hook = bytes(data[head:head + len(_STOCK_HOOK)])
    cave = bytes(data[CAVE_OFFSET:CAVE_OFFSET + CAVE_SPACE])
    if hook == _STOCK_HOOK and not any(cave):
        return "stock"
    if hook == _hook() and cave == _CAVE + bytes(CAVE_SPACE - len(_CAVE)):
        return "patched"
    return None


def exe_state(exe_path: str) -> bool | None:
    """Whether the WoW.exe at ``exe_path`` has Auto Dismount: True, False, or None when it cannot be read or is another build."""
    try:
        with open(exe_path, "rb") as f:
            data = f.read(CAVE_OFFSET + CAVE_SPACE)
    except OSError:
        return None
    state = layout_of(data)
    return None if state is None else state == "patched"


def patches(enabled: bool) -> list:
    """Every (file offset, bytes) the setting writes; off writes the stock bytes back."""
    if enabled:
        return [(CAVE_OFFSET, _CAVE), (HOOK_OFFSET, _hook())]
    return [(HOOK_OFFSET, _STOCK_HOOK), (CAVE_OFFSET, bytes(len(_CAVE)))]


def patches_for(data, enabled: bool) -> list:
    """``patches`` for this WoW.exe's bytes: none at all when it is another build, or when the space is in use (a jump
    into code that is not there would crash the game), and none when off and nothing is patched."""
    state = layout_of(data)
    if state is None or (state == "stock" and not enabled):
        return []
    return patches(enabled)
