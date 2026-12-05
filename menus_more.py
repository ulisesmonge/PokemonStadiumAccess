"""
Text that is on screen but has no cursor variable of its own: the Game
Pak check and the saved-battle dialogs of Menu Select, the save panel
and the win record between battles, the Surfing Pikachu reward, and
fuller versions of the Game Pak select / Transfer Pak error readers.

Same contract as menus.py: return the highlighted text, "" when the
screen is loaded but nothing is focused, None when it isn't loaded.

Several of these screens keep their cursor in a CPU register, not in a
variable. Every screen ends its frame in func_80007778, which parks the
game thread in osRecvMesg until the next frame, so the thread's saved
context and stack tell which function is waiting and with what values
(see _parked). Register and stack offsets come from the ROM's own code.
"""

import time
from typing import Callable, Optional

import menus_extra as extra
import party
from menus import _MS_DESC, _MS_LABEL, _PLACEHOLDER, _t
from n64 import N64Memory
from text import FILE_MOVES, RomText, decode
from userdata import items, t

Reader = Callable[[N64Memory, RomText], Optional[str]]


def _u32(data: bytes, off: int) -> int:
    return int.from_bytes(data[off:off + 4], "big")


def _s16(data: bytes, off: int) -> int:
    return int.from_bytes(data[off:off + 2], "big", signed=True)


def _join(parts) -> str:
    """Sentences in a row, without doubling the full stops."""
    return " ".join(p if p[-1] in ".?!" else p + "." for p in parts if p)


# -- Where the game thread is waiting ---------------------------------------------

_GAME_THREAD = 0x8007F730    # OSThread pThreads (main.c), id 6
_RECV_RESUME = 0x80056B38    # osRecvMesg, after jal __osEnqueueAndYield
_RA_FRAME_WAIT = 0x80001B98  # func_80001B7C, after jal osRecvMesg
_RA_FRAME_END = 0x8000779C   # func_80007778, after jal func_80001B7C


def _parked(mem: N64Memory) -> Optional[tuple[int, int, tuple[int, ...]]]:
    """(return address, stack pointer, s0..s7) of the function that
    called func_80007778, while the game thread sleeps until the next
    frame. None at any other moment.

    Frames above the saved sp: osRecvMesg 0x28 (s0 +0x14, s1 +0x18,
    ra +0x1C), func_80001B7C 0x18 (ra +0x14), func_80007778 0x18
    (ra +0x14). s2..s7 are untouched down there, so the thread context
    still has the caller's."""
    th = mem.read(_GAME_THREAD, 0x120)
    if (th is None or _u32(th, 0x14) != 6 or th[0x11] != 8      # OS_STATE_WAITING
            or _u32(th, 0x11C) != _RECV_RESUME):
        return None
    sp = _u32(th, 0xF4)
    frames = mem.read(sp, 0x58) if mem.is_ptr(sp) else None
    if (frames is None or _u32(frames, 0x1C) != _RA_FRAME_WAIT
            or _u32(frames, 0x3C) != _RA_FRAME_END):
        return None
    regs = (_u32(frames, 0x14), _u32(frames, 0x18)) + tuple(
        _u32(th, 0xAC + 8 * i) for i in range(6))
    return _u32(frames, 0x54), sp + 0x58, regs


def _site(mem: N64Memory, base: int) -> Optional[tuple[int, int, tuple[int, ...]]]:
    """_parked, with the return address as a link-time address of the
    fragment at `base` (0 when the caller is some other code)."""
    spot = _parked(mem)
    real = mem.frag(base)
    if spot is None or real is None:
        return None
    off = spot[0] - real
    return (base + off if 0 <= off < 0x100000 else 0), spot[1], spot[2]


# A read can land between two frames, when the thread is not parked;
# the last answer stands for that long.
_HOLD = 0.4
_held: dict[str, tuple[float, str]] = {}


def _hold(name: str, text: str) -> str:
    _held[name] = (time.monotonic(), text)
    return text


def _recall(name: str) -> Optional[str]:
    entry = _held.get(name)
    return entry[1] if entry and time.monotonic() - entry[0] < _HOLD else None


_MAIN_POOL_STATE = 0x800A60E0   # gMainPool.mainState


def _pool_tag(mem: N64Memory) -> Optional[bytes]:
    """Name given to the newest main_pool_push_state ('msel', 'chck'...)."""
    state = mem.ptr(_MAIN_POOL_STATE)
    return mem.read(state - 4, 4) if state else None


# -- Saved (suspended) battle ---------------------------------------------------------

_SAVE_SLOT = 0x800AE4E8 + 2 * 0xC   # D_800AE4E8[2]: +0 flags, +4 data pointer
_SAVE_BATTLE = 0x1D20               # in the data: +0 used, +2 unk_func_800281D4


def _saved_battle(mem: N64Memory) -> Optional[bytes]:
    """mode, stage, battle, round 2, continues (func_80028320)."""
    data = mem.ptr(_SAVE_SLOT + 4)
    if not (mem.s32(_SAVE_SLOT) or 0) & 1 or data is None:
        return None
    rec = mem.read(data + _SAVE_BATTLE, 0x22)
    return rec[2:] if rec and rec[0] & 1 else None


def _battle_summary(txt: RomText, file_no: int, rec: Optional[bytes]) -> list[str]:
    """The saved battle as func_82D03DC0 (file 0xE) and func_84B0EF14
    (file 0x1B) write it: cup or castle, ball or gym, battle, continues."""
    if rec is None or not 1 <= rec[0] <= 7:
        return []
    mode, stage, battle, round2, left = rec[:5]

    def numbered(index: int, alt: int) -> str:
        if file_no == 0xE:
            return (txt.get(0xE, index) or "").replace("#01", str(battle))
        return f"{_t(txt, 0x1B, alt)} {battle}"

    cup = _t(txt, file_no, mode - 1)
    if round2 == 1:                       # the game puts an R-2 mark here
        cup = f"{cup}, {t('stadium_round', number=2)}"
    parts = [cup]
    if mode == 7:
        parts.append(_t(txt, file_no, 0x13 + stage))
        if stage >= 8:
            parts.append(numbered(0x30, 0x1B))
        elif battle < 4:
            parts.append(numbered(0x2E, 0x37))
        else:
            parts.append(_t(txt, file_no, 0x2F if file_no == 0xE else 0x3E))
        return parts
    if mode in (3, 6):
        parts.append(_t(txt, file_no, 7 + stage))
    parts.append(_t(txt, file_no, 0xA + battle))
    if file_no == 0xE:
        parts.append((txt.get(0xE, 0x31) or "").replace("#01", str(left)))
    else:
        parts.append(f"{_t(txt, 0x1B, 0x2C)} {left}")
    return parts


# -- Menu Select (fragment 57, text file 0xE) ------------------------------------------

_MS = 0x82D00000
_MS_CURSOR = 0x82D06FA0      # D_82D06FA0; 7 = no main menu
_MS_LOCKED = 0x82D0ABA4
_MS_PAKS = 0x82D0AB38        # D_82D0AB38[4], 0x16 each
_MS_SWITCH = 0x82D0AB90      # D_82D0AB90.unk_00 == 0x1F8: round switch offered
_MS_HAS_SAVE = 0x82D0ABA8
_MS_BOX = 0x82D0ABD0
_ROUND_2 = party.GAME_DATA + 0x11F2

# Code ranges of the functions that can be waiting for the next frame.
_MS_CHECK_DRAW = (0x82D02ED0, 0x82D02FB8)     # func_82D02ED0
_MS_DIALOG_DRAW = (0x82D043CC, 0x82D0442C)    # func_82D043CC, frame 0x18
_MS_DELETE = (0x82D0442C, 0x82D04590)         # func_82D0442C
_MS_SUSPEND = (0x82D04590, 0x82D04904)        # func_82D04590


def _ms_pak_panel(txt: RomText, number: int, pak: bytes) -> str:
    """One panel of the Game Pak check (func_82D02870 / func_82D02454)."""
    status, version, saved_ok = pak[0], pak[1], pak[3]
    who = t("controller", number=number)
    if version and status == 0:
        # "ID" is written by the game's code, not taken from a text file.
        told = f"{decode(pak[8:])}, ID {int.from_bytes(pak[6:8], 'big'):05d}"
        if not saved_ok:
            told += f". {_t(txt, 0xE, 0x21)}"
    elif version:
        told = _t(txt, 0xE, 0x20)
    elif status == 2:
        told = _t(txt, 0xE, 0x22)
    else:
        told = f"{_t(txt, 0xE, 0x1D)} {_t(txt, 0xE, 0x1F)}"
    return f"{who}: {told}"


def pak_check(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Game Pak check shown before Menu Select; A accepts, B goes back."""
    if mem.s16(_MS_CURSOR) is None:
        return None
    spot = _site(mem, _MS)
    shown = (_pool_tag(mem) == b"chck"
             or (spot is not None and _MS_CHECK_DRAW[0] <= spot[0] < _MS_CHECK_DRAW[1]))
    return _t(txt, 0xE, 0x24) if shown else None


def pak_check_intro(mem: N64Memory, txt: RomText) -> str:
    paks = mem.read(_MS_PAKS, 4 * 0x16)
    if paks is None:
        return ""
    parts = [f"{_t(txt, 0xE, 0x1D)} {_t(txt, 0xE, 0x1E)}"]
    parts += [_ms_pak_panel(txt, i + 1, paks[i * 0x16:(i + 1) * 0x16]) for i in range(4)]
    parts.append(_t(txt, 0xE, 0x23))
    return _join(parts)


def _ms_dialog(mem: N64Memory) -> Optional[tuple[str, int, int]]:
    """(dialog, how far open, cursor) from the arguments func_82D043CC
    was called with; they sit at the bottom of its caller's frame.
    ("", 0, 0) when neither dialog is up, None when it can't be told."""
    spot = _site(mem, _MS)
    real = mem.frag(_MS)
    if spot is None or real is None:
        return None
    ret, sp, _ = spot
    frame = mem.read(sp, 0x2C)
    if not _MS_DIALOG_DRAW[0] <= ret < _MS_DIALOG_DRAW[1] or frame is None:
        return "", 0, 0
    caller = _MS + _u32(frame, 0x14) - real
    if _MS_SUSPEND[0] <= caller < _MS_SUSPEND[1]:
        return "suspend", _s16(frame, 0x1A), _s16(frame, 0x1E)
    if _MS_DELETE[0] <= caller < _MS_DELETE[1]:
        return "delete", _s16(frame, 0x26), _s16(frame, 0x2A)
    return "", 0, 0


def _ms_dialog_option(mem: N64Memory, txt: RomText, which: str, first: int,
                      count: int) -> Optional[str]:
    if mem.s16(_MS_CURSOR) is None:
        return None
    dialog = _ms_dialog(mem)
    if dialog is None:
        return _recall(which)
    name, opened, cur = dialog
    if name != which:
        _held.pop(which, None)
        return None
    shown = opened == 8 and 0 <= cur < count
    return _hold(which, _t(txt, 0xE, first + cur) if shown else "")


def menu_select_delete(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Yes / No under "Saved battle data will be deleted. Is this OK?"."""
    return _ms_dialog_option(mem, txt, "delete", 0x27, 2)


def menu_select_delete_intro(mem: N64Memory, txt: RomText) -> str:
    return _join([_t(txt, 0xE, 0x25), _t(txt, 0xE, 0x26)])


def menu_select_suspend(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Yes / No / Delete under "Saved battle data exists. CONTINUE?"."""
    text = _ms_dialog_option(mem, txt, "suspend", 0x2B, 3)
    if text is not None or _ms_dialog(mem) is not None:
        return text
    # The thread could not be read: the dialog follows the main menu when
    # Stadium was chosen with a saved battle, after its pool state is gone.
    if (mem.s16(_MS_CURSOR) == 0 and mem.s32(_MS_HAS_SAVE) == 1
            and _pool_tag(mem) not in (None, b"msel", b"chck")):
        return ""
    return None


def menu_select_suspend_intro(mem: N64Memory, txt: RomText) -> str:
    parts = [_t(txt, 0xE, 0x29)]
    parts += _battle_summary(txt, 0xE, _saved_battle(mem))
    parts += [_t(txt, 0xE, 0x2A), _t(txt, 0xE, 0x32)]
    return _join(parts)


def menu_select_message(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Why Event Battle or 2P Battle can't start: one line per controller."""
    box = mem.read(_MS_BOX, 0x0C)
    if box is None or box[0] not in (1, 2):
        return None
    lines = []
    for number, off in ((1, 8), (2, 10)):
        reason = _s16(box, off)
        if 1 <= reason <= 4:
            lines.append(f"{t('controller', number=number)}: {_t(txt, 0xE, 0x32 + reason)}")
    return _join(lines)


def _ms_switch(mem: N64Memory) -> bool:
    return mem.u16(_MS_SWITCH) == 0x1F8


def menu_select(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Main choices; the Stadium panel changes picture with the round."""
    cur = mem.s16(_MS_CURSOR)
    if cur is None:
        return None
    if not 0 <= cur < 7:
        return ""
    label = _t(txt, 0xE, _MS_LABEL[cur])
    if cur == 0 and _ms_switch(mem):
        label = f"{label}, {t('stadium_round', number=2 if mem.u8(_ROUND_2) == 1 else 1)}"
    desc = 0x46 if mem.s32(_MS_LOCKED) else _MS_DESC[cur]
    return f"{label}. {_t(txt, 0xE, desc)}"


def menu_select_intro(mem: N64Memory, txt: RomText) -> str:
    cur = mem.s16(_MS_CURSOR)
    if cur is None or not 0 <= cur < 7:
        return ""
    parts = [_t(txt, 0xE, 0x3B)]
    if _ms_switch(mem):
        parts.append(t("button_prefix", button=items("move_buttons")[1],
                       text=f"{_t(txt, 0xE, 0x3C)} {_t(txt, 0xE, 0x3D)}"))
    return _join(parts)


# -- Between battles (fragment 63, text file 0x1B) -------------------------------------

_PB_INFO = 0x84B2665C        # D_84B26640.unk_1C: +0 state, +1 panel, +4 cursor
_SIDES = party.GAME_DATA + 0x1194   # two of 0x28: +1 players, +8 teams, +0x1E wins
_TEAM_ROSTER = 0x214         # team -> unk_D_800AE540_0874: +0x14 / +0x220 names


def _side_players(mem: N64Memory, txt: RomText, side: bytes) -> str:
    """Who plays a side, as func_84B0E948 shows it with pictures."""
    teams = [tm for tm in (_u32(side, 8), _u32(side, 0xC))[:max(1, min(side[1], 2))]
             if mem.is_ptr(tm)]
    heads = [mem.read(tm, 2) for tm in teams]
    heads = [h for h in heads if h]
    if len(heads) == 1 and heads[0][0] & 2:
        return _t(txt, 0xF, 15)
    return " & ".join(t("player_number", number=n + 1) for n in sorted(h[1] for h in heads))


def _record(mem: N64Memory, txt: RomText) -> str:
    sides = mem.read(_SIDES, 0x50)
    if sides is None:
        return ""
    parts = [_t(txt, 0x1B, 0x38)]
    for i in (0, 1):
        side = sides[i * 0x28:(i + 1) * 0x28]
        parts.append(f"{_side_players(mem, txt, side)} {side[0x1E]} {_t(txt, 0x1B, 0x39)}".strip())
    return _join(parts)


def _card_names(mem: N64Memory) -> str:
    """Names under the two portraits (func_84B00D3C): none in modes 0 and 9."""
    mode = mem.s8(party.GAME_DATA)
    sides = mem.read(_SIDES, 0x50)
    if mode is None or mode in (0, 9) or sides is None:
        return ""
    names = []
    for i in (0, 1):
        team = _u32(sides, i * 0x28 + 8)
        roster = mem.ptr(team + _TEAM_ROSTER) if mem.is_ptr(team) else None
        raw = mem.read(roster + (0x14 if i == 0 or mode == 10 else 0x220), 16) if roster else None
        name = decode(raw) if raw and all(b == 0 or b >= 0x20 for b in raw[:raw.find(b"\0")]) else ""
        if name:
            names.append(name)
    return ", ".join(names)


def post_battle_intro(mem: N64Memory, txt: RomText) -> str:
    """Banner, the names on the two cards and the win record."""
    info = mem.read(_PB_INFO, 6)
    if info is None:
        return ""
    record = ""
    if info[1] == 9 and info[0] in (1, 3):
        if info[0] == 1:
            return ""            # the record box is still opening
        record = _record(mem, txt)
    # The banner goes with a box of this screen; the fragment is also
    # loaded, with nothing of its own to show, while the teams are picked.
    if not record and not extra.post_battle(mem, txt):
        return ""
    return _join([extra.post_battle_intro(mem, txt), record])


def post_battle_save(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Save / Continue w/o saving, when a saved battle already exists."""
    info = mem.read(_PB_INFO, 6)
    if info is None or info[1] != 10 or info[0] not in (1, 3):
        return None
    cur = _s16(info, 4)
    if info[0] == 1 or not 0 <= cur < 2:
        return ""
    if cur == 0:
        return _join([_t(txt, 0x1B, 0x3C), _t(txt, 0x1B, 0x3F)])
    return _t(txt, 0x1B, 0x3D)


def post_battle_save_intro(mem: N64Memory, txt: RomText) -> str:
    parts = [_t(txt, 0x1B, 0x3A)]
    parts += _battle_summary(txt, 0x1B, _saved_battle(mem))
    parts.append(_t(txt, 0x1B, 0x3B))
    return _join(parts)


# -- Surfing Pikachu reward (fragment 66, text files 0x1C and 0x25) --------------------

_PK = 0x83200000
_PK_LAST = 0x83201F58        # D_83201F58: message the last finished step showed
_PK_MOVES = 0x832027D5       # D_832027C8.unk_04.unk_09: Pikachu's four moves

# Waiting function -> where its message pointer is: s-register number,
# or -(offset) from its stack pointer for an argument kept on the stack.
_PK_STEPS = (
    (0x832007A4, 0x8320084C, 1),       # func_832007A4: timed message, s1
    (0x8320084C, 0x83200934, 0),       # func_8320084C: message until A, s0
    (0x83200934, 0x83200ADC, 7),       # func_83200934: next message scrolls in, s7
    (0x83200ADC, 0x83200CD8, -0x38),   # func_83200ADC: Yes / No, cursor s1
    (0x83200CD8, 0x83200FF8, -0x30),   # func_83200CD8: move to forget, cursor s0
)
_PK_SAVING = (0x832016F4, 0x832018DC)  # func_832016F4, argument at sp+0x18

_pk_asked: list = [None, 0, False]     # question, cursor it opened with, moved since


def _pk_text(mem: N64Memory, pointer: int) -> str:
    raw = mem.cstring(pointer, 160) if mem.is_ptr(pointer) else None
    return _PLACEHOLDER.sub("", decode(raw)).strip() if raw else ""


def _pk_choice(question: str, cur: int, option: str) -> str:
    """The question with the option it opens on; then options alone."""
    if _pk_asked[0] != question:
        _pk_asked[:] = [question, cur, False]
    if cur != _pk_asked[1]:
        _pk_asked[2] = True
    return option if _pk_asked[2] else _join([question, option])


def pikachu_surf(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Each message of the dialog as it comes up, and its choices."""
    if mem.frag(_PK) is None:
        return None
    spot = _site(mem, _PK)
    if spot is None:
        held = _recall("pikachu")
        # Without the thread, at least the message that just ended.
        return held if held is not None else _pk_text(mem, mem.u32(_PK_LAST) or 0)
    ret, sp, regs = spot
    text = ""
    if _PK_SAVING[0] <= ret < _PK_SAVING[1]:
        step = mem.s32(sp + 0x18)
        lines = [0xE, 0x12] if step == 0 else [0xE, {2: 0x14, 3: 0x15}.get(step), 0x13]
        text = _join(_t(txt, 0x1C, i) for i in lines if i is not None)
    for start, end, where in _PK_STEPS:
        if not start <= ret < end:
            continue
        message = _pk_text(mem, regs[where] if where >= 0 else mem.u32(sp - where) or 0)
        if start == 0x83200ADC:
            cur = regs[1]
            text = _pk_choice(message, cur, _t(txt, 0x1C, 0x10 + cur)) if cur in (0, 1) else message
        elif start == 0x83200CD8:
            cur = regs[0]
            move = mem.u8(_PK_MOVES + cur) if 0 <= cur < 4 else None
            text = _pk_choice(message, cur, party.move_name(txt, move)) if move else message
        else:
            text = message
    return _hold("pikachu", text)


# -- Game Pak select (fragment 33, text file 0x1F) -------------------------------------

_GAME_STATE = 0x80075668
_PS_CURSOR = 0x81304000      # D_81304000; negative = no Pokémon Game Pak at all
_PS_PAKS = 0x81303FA8        # D_81303FA8[4], 0x16 each
_PAK_STATE = 0x800AC910      # D_800AC910[4], 0x58 each; +0 flags
_PS_PROBLEM_LAB = {0x14: 0xF, 0x13: 0x10, 0x15: 0xE, 0x16: 0x11}
_PS_PROBLEM = {0x15: 0xE}


def _ps_problem(mem: N64Memory, slot: int, pak: bytes) -> Optional[int]:
    """Text under the highlighted panel (func_81300254 / func_81300314)."""
    status, version, saved_ok = pak[0], pak[1], pak[3]
    if version:
        if status:
            code = 0x14
        elif not (mem.u16(_PAK_STATE + slot * 0x58) or 0) & 0x2000:
            code = 0x16
        else:
            code = 0 if saved_ok else 0x13
    else:
        code = 0x15 if status == 2 else 0
    table = _PS_PROBLEM_LAB if mem.s32(_GAME_STATE) == 0x25 else _PS_PROBLEM
    return table.get(code)


def pak_select(mem: N64Memory, txt: RomText) -> Optional[str]:
    cur = mem.s16(_PS_CURSOR)
    if cur is None:
        return None
    if not 0 <= cur < 4:
        return _t(txt, 0x1F, 0x13)
    pak = mem.read(_PS_PAKS + cur * 0x16, 0x16)
    if pak is None:
        return ""
    parts = [t("controller", number=cur + 1)]
    if pak[0] == 0:
        parts.append(f"{decode(pak[8:])}, ID {int.from_bytes(pak[6:8], 'big'):05d}")
    problem = _ps_problem(mem, cur, pak)
    if problem is not None:
        parts.append(_t(txt, 0x1F, problem))
    return _join(parts)


def pak_select_intro(mem: N64Memory, txt: RomText) -> str:
    cur = mem.s16(_PS_CURSOR)
    return _t(txt, 0x1F, 0x12) if cur is not None and cur >= 0 else ""


# -- Transfer Pak error (fragment 32, text file 0xD) -----------------------------------

_PE_PORT = 0x81100930        # D_81100930: controller the picture points at
_PE_CODE = 0x81100934


def pak_error(mem: N64Memory, txt: RomText) -> Optional[str]:
    code = mem.s32(_PE_CODE)
    port = mem.s32(_PE_PORT)
    if code is None:
        return None
    if not 1 <= code <= txt.count(0xD):
        return ""
    who = t("controller", number=port + 1) if port is not None and 0 <= port < 4 else ""
    return _join([who, _t(txt, 0xD, code - 1)])


# Deepest first; see the report for where each goes in screens.READERS.
READERS: tuple[tuple[str, Reader], ...] = (
    ("pikachu_surf", pikachu_surf),
    ("post_battle_save", post_battle_save),
    ("pak_error", pak_error),
    ("pak_select", pak_select),
    ("pak_check", pak_check),
    ("menu_select_delete", menu_select_delete),
    ("menu_select_suspend", menu_select_suspend),
    ("menu_select_message", menu_select_message),
    ("menu_select", menu_select),
)

INTROS: dict[str, Callable[[N64Memory, RomText], str]] = {
    "post_battle": post_battle_intro,
    "post_battle_save": post_battle_save_intro,
    "pak_select": pak_select_intro,
    "pak_check": pak_check_intro,
    "menu_select_delete": menu_select_delete_intro,
    "menu_select_suspend": menu_select_suspend_intro,
    "menu_select": menu_select_intro,
}
