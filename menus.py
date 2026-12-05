"""
Menu focus reader.

Each screen of the game is its own relocatable "fragment" with its own
cursor variable. A reader returns the text for whatever is highlighted,
or None when its fragment isn't loaded. Addresses are link-time ones
from the pret/pokestadium decompilation; N64Memory resolves them.

Text comes from the game's own string tables whenever the screen has
text; plain English is used only where the game shows a picture.
"""

import re
from typing import Callable, Optional

import party
from n64 import N64Memory
from text import RomText, decode
from userdata import items, t

_PLACEHOLDER = re.compile(r"#\d\d")

Reader = Callable[[N64Memory, RomText], Optional[str]]


def _t(txt: RomText, file_no: int, index: int) -> str:
    """A string of the game's own text."""
    return _PLACEHOLDER.sub("", txt.get(file_no, index) or "").strip()


def _level(txt: RomText, mon: party.Mon) -> str:
    return t("mon_level", name=party.mon_name(txt, mon), level=mon.level)


# -- Menu Select: Stadium / Event Battle / Options / Gallery / Battle Now ---

_MS_LABEL = (0x3E, 0x40, 0x41, 0x44, 0x3F, 0x42, 0x43)
_MS_DESC = (0x37, 0x38, 0x39, 0x45, 0x3A, 0x3A, 0x3A)


def menu_select(mem: N64Memory, txt: RomText) -> Optional[str]:
    cur = mem.s16(0x82D06FA0)
    if cur is None:
        return None
    if not 0 <= cur < 7:
        return ""
    locked = mem.s32(0x82D0ABA4)
    desc = 0x46 if locked else _MS_DESC[cur]
    return f"{_t(txt, 0xE, _MS_LABEL[cur])}. {_t(txt, 0xE, desc)}"


# -- Area Select: Stadium, Free Battle, Gym Leader Castle... ---------------

def area_select(mem: N64Memory, txt: RomText) -> Optional[str]:
    cur = mem.s16(0x822031D8)
    if cur is None:
        return None
    return _t(txt, 0x17, cur) if 0 <= cur < 8 else ""


# -- Options ----------------------------------------------------------------

def options(mem: N64Memory, txt: RomText) -> Optional[str]:
    cur = mem.s16(0x82C01664)
    flags = mem.u16(0x82C01666)
    if cur is None or flags is None:
        return None
    if not 0 <= cur < 4:
        return ""
    label = _t(txt, 0x15, 5 + cur)
    if cur == 0:
        return f"{label}: {_t(txt, 0x15, flags & 1)}"
    if cur == 1:
        return f"{label}: {_t(txt, 0x15, 2 + ((flags >> 1) & 1))}"
    return label


# -- Stadium: cup, round, Battle/Rules/Registration -------------------------

def cup_select(mem: N64Memory, txt: RomText) -> Optional[str]:
    cur = mem.s16(0x84103CC8)
    if cur is None:
        return None
    if cur == 6:
        return t("cancel")
    if not 0 <= cur < 6:
        return ""
    return f"{_t(txt, 0x13, cur)}. {_t(txt, 0x13, cur + 6)}"


def round_select(mem: N64Memory, txt: RomText) -> Optional[str]:
    cur = mem.s16(0x82E023A8)
    top = mem.s16(0x82E023AA)
    if cur is None or top is None:
        return None
    return t("option_of", number=cur + 1, total=top + 1)


def battle_submenu(mem: N64Memory, txt: RomText) -> Optional[str]:
    cur = mem.s16(0x82B0114C)
    if cur is None:
        return None
    return _t(txt, 0x18, 4 + cur) if 0 <= cur < 3 else ""


# -- Free Battle setup --------------------------------------------------------

_FB_RULES = (2, 3, 6, 7, 8)


def free_battle(mem: N64Memory, txt: RomText) -> Optional[str]:
    phase = mem.s16(0x84002D16)
    if phase is None:
        return None
    if phase == 1:
        side = mem.s16(0x84002D18) or 0
        return f"{_t(txt, 0xF, 1)}. " + t("side_one_position", number=side + 1)
    if phase == 2:
        opp = mem.s16(0x84002D1A) or 0
        who = _t(txt, 0xF, 15) if opp == 3 else t("position", number=opp + 1)
        return f"{_t(txt, 0xF, 1)}. " + t("opponent_choice", who=who)
    if phase == 3:
        cur = mem.s16(0x84002D20) or 0
        if 0 <= cur < 5:
            return f"{_t(txt, 0xF, 0)}. {_t(txt, 0xF, _FB_RULES[cur])}"
    if phase == 4:
        cur = mem.s16(0x84002D30) or 0
        if 0 <= cur < 3:
            return f"{_t(txt, 0xF, 15)}{_t(txt, 0xF, 10)}: {_t(txt, 0xF, 11 + cur)}"
    return ""


# -- Gym Leader Castle -------------------------------------------------------

def gym_castle(mem: N64Memory, txt: RomText) -> Optional[str]:
    cur = mem.s16(0x84A030E0)
    if cur is None:
        return None
    if 0 <= cur < 8 or cur in (10, 11):
        return _t(txt, 0x19, cur)
    return ""


# -- Event Battle -------------------------------------------------------------

_EV_GRID = (0x15, 0x18, 0x1A, 0x19, 0x1B, 0x1C)
_ev_last: tuple[int, int] = (-1, -1)
_ev_text = ""


def event_battle(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Two cursors (grid and bottom row); speak whichever moved last."""
    global _ev_last, _ev_text
    grid = mem.s16(0x82305A2A)
    row = mem.s16(0x82305A2C)
    if grid is None or row is None:
        _ev_last = (-1, -1)
        return None
    if row != _ev_last[1] and _ev_last[1] != -1 and 0 <= row < 3:
        _ev_text = _t(txt, 0x10, 0x1D + row)
    elif grid != _ev_last[0] and 0 <= grid < 6:
        _ev_text = _t(txt, 0x10, _EV_GRID[grid])
    _ev_last = (grid, row)
    return _ev_text


# -- Order select: pick 3 of your 6 with the buttons --------------------------

ORDER_BUTTONS = items("order_buttons")
_ORDER_COUNT = 0x8480379C     # s32 number of player structs
_ORDER_PLAYERS = 0x848037A0   # structs of 0x4B20 bytes, side 0 first


def _order_structs(mem: N64Memory) -> list[tuple[bytes, list[party.Mon], bool, str]]:
    """(header bytes, the six Pokémon, is COM, trainer name) per player panel."""
    count = mem.s32(_ORDER_COUNT)
    if count is None or not 0 < count <= 4:
        return []
    out = []
    for i in range(count):
        d = mem.read(_ORDER_PLAYERS + i * 0x4B20, 0x20)
        if d is None:
            return []
        size = min(d[0x17], 6)
        mons_addr = int.from_bytes(d[0x18:0x1C], "big")
        entry = int.from_bytes(d[0x1C:0x20], "big")
        mons = []
        if mem.is_ptr(mons_addr):
            for n in range(size):
                mon = party.read_mon(mem, mons_addr + n * party.MON_SIZE)
                if mon:
                    mons.append(mon)
        flags = mem.u8(entry) if mem.is_ptr(entry) else 0
        raw = mem.read(entry + party.TEAM_NAME_OFF, 16) if mem.is_ptr(entry) else None
        out.append((d, mons, bool((flags or 0) & 2), decode(raw) if raw else ""))
    return out


def order_select(mem: N64Memory, txt: RomText) -> Optional[str]:
    if mem.s32(_ORDER_COUNT) is None:
        return None
    structs = _order_structs(mem)
    mine = next((s for s in structs if not s[2]), None)
    if mine is None:
        return ""
    d, mons = mine[:2]
    phase, confirm, count = d[0x05], d[0x0A], d[0x0B]
    if phase == 1:
        return f"{_t(txt, 0x12, 4)} {_t(txt, 0x12, 5 + (confirm & 1))}"
    if phase == 2:
        return _t(txt, 0x12, 7)
    if phase == 3:
        return _t(txt, 0x12, 8)
    if phase == 4 and d[0x16] < len(mons):
        return summary(txt, mons[d[0x16]], 0x12, 9, pp=True)
    if count == 0 or count > 6:
        return _t(txt, 0x12, 0)
    slot = d[0x0C + count - 1]
    name = party.mon_name(txt, mons[slot]) if slot < len(mons) else t("slot", number=slot + 1)
    return f"{count}: {name}"


def order_select_help(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Which button picks which Pokémon, then the rival's six."""
    structs = _order_structs(mem)
    mine = next((s for s in structs if not s[2]), None)
    if mine is None:
        return None
    parts = [t("button_prefix", button=ORDER_BUTTONS[i], text=_level(txt, m))
             for i, m in enumerate(mine[1])]
    return ". ".join(parts + _order_opponents(txt, structs, mine))


def _order_opponents(txt: RomText, structs: list, mine: tuple) -> list[str]:
    """Each rival panel as the screen shows it: trainer name, then
    the six Pokémon with their levels."""
    parts = []
    for other in structs:
        if other is not mine and other[0][3] != mine[0][3]:
            names = ", ".join(t("mon_level_short", name=party.mon_name(txt, m),
                                level=m.level) for m in other[1])
            who = t("trainer_team", trainer=other[3], team=names) if other[3] else names
            parts.append(t("opponent", text=who))
    return parts


def order_select_intro(mem: N64Memory, txt: RomText) -> str:
    """Who you are about to fight, said once when the screen opens."""
    structs = _order_structs(mem)
    mine = next((s for s in structs if not s[2]), None)
    if mine is None or not mine[1]:
        return ""
    return ". ".join(_order_opponents(txt, structs, mine))


def order_select_moves(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Moves of each of your six, by the button that picks it."""
    mine = next((s for s in _order_structs(mem) if not s[2]), None)
    if mine is None or not mine[1]:
        return None
    return ". ".join(f"{ORDER_BUTTONS[i]}, {party.mon_name(txt, m)}: {mon_moves(txt, m)}"
                     for i, m in enumerate(mine[1]))


# -- Team select: source, rental / Game Boy list, party, registered teams -----

_TS_PANELS = 0x84210D44     # s16 bitmask of panels; used as "loaded" probe
_TS_PROMPT_STATE = 0x84211700
_TS_PROMPT_ID = 0x8423E580
_TS_PROMPT_PAD = 0x8423E584
_TS_PROMPT_CURSOR = 0x8423E58A
_TS_INFO = 0x8423D3A8
_TS_SOURCE_CURSOR = 0x8423E568
_TS_SOURCE_STATE = 0x8423E56C
_TS_LIST = 0x842168A0
_TS_PARTY = 0x84211B50
_TS_REGISTERED = 0x84229EB0
_TS_MENU_FLAG = 0x8423E56A
_TS_MENU_CURSOR = 0x8423D3F8
_TS_ENTRY = 0xCD8           # list / party cell; Pokémon struct at +4
_TS_ROW_NEXT = 0x2688

_TS_PROMPT_OPTIONS = {
    0: (0x15, 0x16, 0x17, 0x18), 4: (0x19, 0x1A, 0x1B), 5: (0x19, 0x1A, 0x1B),
    6: (0x1C, 0x1D, 0x1E), 7: (0x1C, 0x1D, 0x1E), 9: (0x1F, 0x20),
    19: (0x1F, 0x20), 10: (0x15, 0x17, 0x18), 12: (0x26, 0x20),
}
_TS_PROMPT_MESSAGE = {
    1: 0x21, 2: 0x22, 3: 0x23, 16: 0x23, 8: 0x24, 11: 0x25,
    13: 0x27, 14: 0x27, 15: 0x27, 17: 0x29, 18: 0x2A,
}

# Pokémon under the cursor in team select, for the moves hotkey.
focused_mon: Optional[party.Mon] = None


def _ts_mon(mem: N64Memory, entry: int) -> Optional[party.Mon]:
    mon = party.read_mon(mem, entry + 4)
    return mon if mon and mon.valid else None


def _ts_describe(txt: RomText, mon: Optional[party.Mon], prefix: str = "") -> str:
    global focused_mon
    focused_mon = mon
    if mon is None:
        return prefix + t("empty")
    return prefix + _level(txt, mon)


def _ts_list_entry(mem: N64Memory) -> Optional[int]:
    """Address of the list cell under the cursor."""
    row = mem.ptr(_TS_LIST + 0x140)
    col = mem.s16(_TS_LIST + 0x0C)
    steps = mem.s16(_TS_LIST + 0x0E)
    if row is None or col is None or steps is None or not (0 <= col < 3 and 0 <= steps < 8):
        return None
    for _ in range(steps):
        row = mem.ptr(row + _TS_ROW_NEXT)
        if row is None:
            return None
    return row + col * _TS_ENTRY


def team_select(mem: N64Memory, txt: RomText) -> Optional[str]:
    global focused_mon
    if mem.s16(_TS_PANELS) is None:
        focused_mon = None
        return None

    # 1. Prompt box.
    if mem.s16(_TS_PROMPT_STATE) == 2 and mem.u32(_TS_PROMPT_PAD):
        pid = mem.s16(_TS_PROMPT_ID)
        cur = mem.s16(_TS_PROMPT_CURSOR) or 0
        options = _TS_PROMPT_OPTIONS.get(pid)
        if options:
            return _t(txt, 0x1A, options[cur]) if 0 <= cur < len(options) else ""
        if pid in _TS_PROMPT_MESSAGE:
            return _t(txt, 0x1A, _TS_PROMPT_MESSAGE[pid])
        return ""

    # 2. Summary panel, with or without a yes/no question.
    info = mem.read(_TS_INFO, 4)
    if info and info[0] == 1:
        mode, cur = info[1], info[2]
        if 1 <= mode <= 3:
            return f"{_t(txt, 0x1A, mode - 1)}. {_t(txt, 0x1A, 3 + (cur & 1))}"
        entry = mem.ptr(_TS_INFO + 0x2C)
        mon = _ts_mon(mem, entry) if entry else None
        if mon:
            focused_mon = mon
            return summary(txt, mon, 0x1A, 5)
        return ""

    # 3. Where the Pokémon come from.
    if mem.s16(_TS_SOURCE_STATE) == 3:
        cur = mem.s16(_TS_SOURCE_CURSOR)
        if cur is not None and 0 <= cur < 4:
            return f"{_t(txt, 0x1A, 0xB)} " + t("game_boy", number=cur + 1)
        if cur == 4:
            return f"{_t(txt, 0x1A, 0xB)} {_t(txt, 0x1A, 0xE)}"
        if cur == 5:
            return f"{_t(txt, 0x1A, 0xB)} {_t(txt, 0x1A, 0xC)}"
        return ""

    # 4. Rental / Game Boy list.
    if mem.u8(_TS_LIST + 1) in (3, 7, 8, 9, 10):
        entry = _ts_list_entry(mem)
        return _ts_describe(txt, _ts_mon(mem, entry) if entry else None)

    # 5. The six party slots.
    if mem.u8(_TS_PARTY + 1) in (8, 12, 13):
        col = mem.s16(_TS_PARTY + 0x10) or 0
        row = mem.s16(_TS_PARTY + 0x12) or 0
        slot = col + row * 3
        if 0 <= slot < 6:
            mon = _ts_mon(mem, _TS_PARTY + 0x30 + slot * _TS_ENTRY)
            return _ts_describe(txt, mon, t("slot_prefix", number=slot + 1))
        return ""

    # 6. Registered teams.
    if mem.u8(_TS_REGISTERED + 1) in (2, 8):
        index = mem.u8(_TS_REGISTERED + 0x0D) or 0
        return f"{_t(txt, 0x1A, 0xE)} {index + 1}"

    # 7. Register / Check / Delete / Quit menu.
    if mem.s16(_TS_MENU_FLAG) == 1:
        cur = mem.s16(_TS_MENU_CURSOR)
        if cur is not None and 0 <= cur < 4:
            return _t(txt, 0x1A, 0x49 + cur)
    return ""


def mon_moves(txt: RomText, mon: party.Mon, pp: bool = False) -> str:
    """Moves with their types (the game colours each move by type)."""
    return ". ".join(
        t("move_type_pp" if pp else "move_type", move=party.move_name(txt, m),
          type=party.move_type(txt, m), pp=mon.pp[i])
        for i, m in enumerate(mon.moves) if m)


def summary(txt: RomText, mon: party.Mon, file_no: int, first: int,
            pp: bool = False) -> str:
    """The summary panel as drawn: level, types, HP and stats, moves.
    The labels are the game's: four stats then TYPE 1 / TYPE 2 from
    string `first` of `file_no`, and HP from file 6."""
    def label(i: int) -> str:
        return _t(txt, file_no, first + i).rstrip("/")

    types = ", ".join(f"{label(4 + i)} {name}"
                      for i, name in enumerate(party.mon_types(txt, mon)))
    stats = [f"{_t(txt, 6, 8)} {mon.max_hp}"]
    stats += [f"{label(i)} {value}" for i, value in enumerate(mon.stats)]
    parts = [_level(txt, mon), types, ", ".join(stats), mon_moves(txt, mon, pp)]
    return ". ".join(p for p in parts if p)
