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
    return t("mon_level", name=party.mon_label(txt, mon), level=mon.level)


def _fill(txt: RomText, file_no: int, index: int, **values) -> str:
    """A game string with its #NN placeholders filled in: _fill(.., n03=155)."""
    text = txt.get(file_no, index) or ""
    for code, value in values.items():
        text = text.replace("#" + code[1:], str(value))
    return _PLACEHOLDER.sub("", text).strip()


def _say(*parts: Optional[str]) -> str:
    """Join screen texts into sentences without doubling punctuation."""
    out = ""
    for part in parts:
        part = (part or "").strip()
        if not part:
            continue
        if out:
            out += " " if out[-1] in ".!?:," else ". "
        out += part
    return out


class Context:
    """What a screen shows around its cursor (title, heading, panels) is
    said once: when the screen opens (`title`) and when its section
    changes (`head`, tracked by `key`). After that only the focused
    item is returned, until the section changes again."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.key: object = None
        self.focus = ""
        self.prefix = ""
        self.text = ""
        self.open = False

    def say(self, key: object, head: str, focus: str, title: str = "") -> str:
        if not self.open or key != self.key:
            self.prefix = _say("" if self.open else title, head)
            self.key, self.focus, self.open = key, focus, True
        elif focus != self.focus:
            if self.focus:
                self.prefix = ""
            self.focus = focus
        self.text = _say(self.prefix, focus)
        return self.text


def _range(low: int, high: int) -> str:
    return t("level_range", low=low, high=high)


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

_options = Context()


def options(mem: N64Memory, txt: RomText) -> Optional[str]:
    cur = mem.s16(0x82C01664)
    flags = mem.u16(0x82C01666)
    if cur is None or flags is None:
        _options.reset()
        return None
    if not 0 <= cur < 4:
        return ""
    label = _t(txt, 0x15, 5 + cur)
    if cur == 0:
        label = f"{label}: {_t(txt, 0x15, flags & 1)}"
    elif cur == 1:
        label = f"{label}: {_t(txt, 0x15, 2 + ((flags >> 1) & 1))}"
    return _options.say(0, "", label, title=_t(txt, 0x15, 4))


# -- Stadium: cup, round, Battle/Rules/Registration -------------------------

_CUP_LEVELS = {0: (50, 55), 3: (1, 100), 4: (25, 30), 5: (15, 20)}   # D_84102528
_CUP_PROGRESS = 0x84103CF0   # unk_func_80027FA0: +0 flags, +5 / +6 balls won
_ROUND_2 = party.GAME_DATA + 0x11F2


def cup_select(mem: N64Memory, txt: RomText) -> Optional[str]:
    cur = mem.s16(0x84103CC8)
    if cur is None:
        return None
    if cur not in _CUP_LEVELS:
        return ""
    low, high = _CUP_LEVELS[cur]
    name = _t(txt, 0x13, cur)
    if mem.u8(_ROUND_2) == 1:                 # the R-2 mark beside the name
        name = f"{name} {t('round_2')}"
    d = mem.read(_CUP_PROGRESS, 8) or bytes(8)
    if cur == 0:
        won = d[5]
    elif cur == 3:
        won = d[6]
    else:
        won = (int.from_bytes(d[0:2], "big") >> cur) & 1
    trophies = t("trophies", count=won) if won else ""
    level = f"{_t(txt, 0x13, 0xC)} {t('range', low=low, high=high)}"
    return _say(name, level, _t(txt, 0x13, cur + 6), trophies)


def round_select(mem: N64Memory, txt: RomText) -> Optional[str]:
    """The four balls of POKé CUP and PRIME CUP (pictures, no text);
    the ones not yet reached cannot be picked."""
    cur = mem.s16(0x82E023A8)
    top = mem.s16(0x82E023AA)
    if cur is None or top is None:
        return None
    if mem.u8(party.GAME_DATA) not in (3, 6) or not 0 <= cur < 4:
        return ""
    return _t(txt, 0x1B, 7 + cur)


_SUB_TITLE = (0, 1, 1, 1, 1, 1, 1, 2, 3)     # D_82B0112C, by game mode
_submenu = Context()


def battle_submenu(mem: N64Memory, txt: RomText) -> Optional[str]:
    cur = mem.s16(0x82B0114C)
    if cur is None:
        _submenu.reset()
        return None
    if not 0 <= cur < 3:
        return ""
    mode = mem.u8(party.GAME_DATA)
    title = _t(txt, 0x18, _SUB_TITLE[mode]) if mode is not None and mode < 9 else ""
    return _submenu.say(0, "", _t(txt, 0x18, 4 + cur), title=title)


# -- Free Battle setup --------------------------------------------------------

_FB_RULES = (2, 3, 6, 7, 8)
_FB_LEVELS = ((1, 100), (50, 55), (25, 30), (15, 20), (1, 100))
# D_84002BE8: who each box stands for (pictures 1P..4P and COM).
_FB_SIDE_ONE = ((1,), (1, 2), (1, 3), (1, 4))
_FB_SIDE_TWO = ((2,), (3,), (4,), (), (2, 3), (2, 4), (3, 4))
_free = Context()


def _fb_players(txt: RomText, players: tuple) -> str:
    if not players:
        return _t(txt, 0xF, 15)
    return " & ".join(t("player_tag", number=n) for n in players)


def free_battle(mem: N64Memory, txt: RomText) -> Optional[str]:
    phase = mem.s16(0x84002D16)
    if phase is None:
        _free.reset()
        return None
    title = _t(txt, 0xF, 0)
    side = mem.s16(0x84002D18)
    opp = mem.s16(0x84002D1A)
    if phase == 1 and side is not None and 0 <= side < 4:
        return _free.say(1, _t(txt, 0xF, 1), _fb_players(txt, _FB_SIDE_ONE[side]), title)
    if phase == 2 and opp is not None and 0 <= opp < 7:
        who = _fb_players(txt, _FB_SIDE_TWO[opp])
        return _free.say(2, "", t("opponent_choice", who=who), title)
    if phase == 3:
        cur = mem.s16(0x84002D20) or 0
        if 0 <= cur < 5:
            rule = f"{_t(txt, 0xF, _FB_RULES[cur])}, {_range(*_FB_LEVELS[cur])}"
            return _free.say(3, _t(txt, 0xF, 9), rule, title)
    if phase == 4:
        cur = mem.s16(0x84002D30) or 0
        if 0 <= cur < 3:
            level = f"{_t(txt, 0xF, 15)}{_t(txt, 0xF, 10)}: {_t(txt, 0xF, 11 + cur)}"
            return _free.say(4, "", level, title)
    if phase in (5, 6):                      # the level box opening / closing
        return _free.text
    return ""


# -- Gym Leader Castle -------------------------------------------------------

_GC_CURSOR = 0x84A030E0
_GC_BOX = 0x84A030EC        # s16 height of the key message box; 0x50 = open
_GC_TABLE = 0x84A02F00      # 12 entries of 0x28: +0x20 place, +0x22 leader
_GC_PANELS = 0x84A03138     # 4 trainer panels of 0xC: +0 shown, +8 name
_GC_PROGRESS = 0x84A03180   # unk_func_80027FA0: +0 flags (0x80 castle won), +4 gyms beaten


def _gc_name(txt: RomText, index: int) -> str:
    """Castle strings: leaders live in file 0x22, the rest in 0x19."""
    if index >= 0x1E:
        return _t(txt, 0x22, index)
    return _t(txt, 0x19, index) if index >= 0 else ""


def _gc_entry(mem: N64Memory, cur: int) -> tuple[int, int]:
    d = mem.read(_GC_TABLE + cur * 0x28 + 0x20, 4) if 0 <= cur < 12 else None
    if d is None:
        return -1, -1
    return (int.from_bytes(d[0:2], "big", signed=True),
            int.from_bytes(d[2:4], "big", signed=True))


def gym_castle(mem: N64Memory, txt: RomText) -> Optional[str]:
    cur = mem.s16(_GC_CURSOR)
    if cur is None:
        return None
    if not 0 <= cur < 12:
        return ""
    place, leader = _gc_entry(mem, cur)
    box = mem.s16(_GC_BOX) or 0
    # The cursor sits on the first gym until the screen is set up (the
    # portraits are loaded right after it), and on the old gym while
    # the key message opens and closes.
    if 0 < box < 0x50 or not mem.u32(_GC_TABLE + 7 * 0x28 + 0x24):
        return ""

    # 1. "Received the key from..." after clearing a gym.
    if box == 0x50:
        if cur == 7:
            return _t(txt, 0x19, 0xC)
        if cur == 10:
            return _t(txt, 0x19, 0xD)
        text = txt.get(0x19, 0xE) or ""
        text = text.replace("#36", _gc_name(txt, leader))
        return text.replace("#41", _gc_name(txt, _gc_entry(mem, cur + 1)[1]))

    # 2. The trainers of the gym, shown before you confirm with A.
    panels = [mem.read(_GC_PANELS + i * 0xC, 0xC) for i in range(4)]
    if any(p and p[0] for p in panels):
        people = []
        for i, p in enumerate(panels):
            if not p or not p[0]:
                continue
            raw = mem.read(int.from_bytes(p[8:12], "big"), 16)
            role = _t(txt, 0x19, 8 if i == 3 and cur < 8 else 0xF)
            people.append(f"{role} {decode(raw) if raw else ''}".strip())
        head = _gc_name(txt, place)
        return f"{head}. " * bool(head) + ", ".join(people)

    # 3. The map: the place and who holds it.
    # Beaten gyms carry no mark of their own: the game only lights up
    # the ones that are open, so the mod says which are already won.
    names = [_gc_name(txt, place), _gc_name(txt, leader)]
    d = mem.read(_GC_PROGRESS, 8) or bytes(8)
    won = cur < d[4] if cur < 8 else cur == 10 and bool(d[1] & 0x80)
    if won:
        names.append(t("gym_cleared"))
    if mem.u8(_ROUND_2) == 1:                 # the R-2 mark in the corner
        names.append(t("round_2"))
    return ". ".join(dict.fromkeys(n for n in names if n))


# -- Event Battle -------------------------------------------------------------

_EV_GRID = (0x15, 0x18, 0x1A, 0x19, 0x1B, 0x1C)
_EV_DESC = (0, 1, 5, 3, 6, 7)
_EV_STATE = 0x82305A28      # +0 state, +1 eligible, +2 grid cursor, +4 button
_EV_CHECK = 0x82305A38      # the "not eligible" banner: +1 result
_EV_SETTINGS = 0x82305A40   # +0 state, +1 on, +2 minutes, +4 seconds, +0xC cursor
_EV_ITEMS = 0x82305A50      # 6 boxes of 0x1C: +1 eligible, +0x14 / +0x16 levels
_EV_PANELS = 0x82305AF8     # 2 trainers of 0x4D18
_EV_LIMITS = 0x8230597C     # 6 rules of 8: +4 combined level limit
_event = Context()


def _ev_panel(mem: N64Memory, txt: RomText, base: int) -> str:
    """One trainer panel: name, ID, the six Pokémon and their levels."""
    d = mem.read(base, 0x20)
    if not d or not d[0]:
        return ""
    mons = []
    for i in range(6):
        addr = base + 0x20 + i * party.MON_SIZE
        mon = party.read_mon(mem, addr)
        if not mon or not mon.species:
            continue
        text = t("mon_level_short", name=party.mon_label(txt, mon), level=mon.level)
        if mem.u8(addr + 0x25):               # drawn on a red panel
            text = t("not_eligible", text=text)
        mons.append(text)
    ident = int.from_bytes(d[0x12:0x14], "big")
    out = _say(f"{decode(d[0x14:0x20])}, ID {ident:05d}", ", ".join(mons))
    if not d[3]:                              # flashing over the Pokémon
        rule = int.from_bytes(d[4:6], "big")
        limit = mem.s16(_EV_LIMITS + (rule - 1) * 8 + 4) if 1 <= rule <= 6 else None
        out = _say(out, _fill(txt, 0x10, 9, n03="" if limit is None else limit))
    return out


def event_battle(mem: N64Memory, txt: RomText) -> Optional[str]:
    st = mem.read(_EV_STATE, 8)
    box = mem.read(_EV_SETTINGS, 0x10)
    if st is None or box is None:
        _event.reset()
        return None
    state = st[0]
    title = _t(txt, 0x10, 8)

    if state == 5 and box[0] in (1, 2):       # EVENT BATTLE Settings
        cur = int.from_bytes(box[0xC:0xE], "big", signed=True)
        minutes = int.from_bytes(box[2:4], "big")
        seconds = int.from_bytes(box[4:6], "big")
        rows = (
            f"{_t(txt, 0x10, 0xE)}: {_t(txt, 0x10, 0xC if box[1] == 1 else 0xD)}",
            f"{_t(txt, 0x10, 0x10)}: {_fill(txt, 0x10, 0xF, n02=minutes)}",
            f"{_t(txt, 0x10, 0x11)}: {_fill(txt, 0x10, 0x12, n02=seconds)}",
            _t(txt, 0x10, 0x13),
        )
        focus = rows[cur] if 0 <= cur < 4 else ""
        return _event.say("settings", _t(txt, 0x10, 0xB), focus, title)

    if state == 4:                            # both parties and Battle / Rules / Quit
        row = int.from_bytes(st[4:6], "big", signed=True)
        check = mem.read(_EV_CHECK, 2)
        head = _say(_ev_panel(mem, txt, _EV_PANELS),
                    _ev_panel(mem, txt, _EV_PANELS + 0x4D18),
                    _t(txt, 0x10, 0xA) if check and not check[1] else "")
        focus = _t(txt, 0x10, 0x1D + row) if 0 <= row < 3 else ""
        return _event.say("parties", head, focus, title)

    if state == 3:                            # the cups, Settings and Cancel
        grid = int.from_bytes(st[2:4], "big", signed=True)
        if not 0 <= grid < 6:
            return ""
        name = _t(txt, 0x10, _EV_GRID[grid])
        item = mem.read(_EV_ITEMS + grid * 0x1C, 0x1C)
        if grid < 4 and item:
            low = int.from_bytes(item[0x14:0x16], "big")
            high = int.from_bytes(item[0x16:0x18], "big")
            name = f"{name}, {_range(low, high)}"
            if not item[1]:                   # red name: your party cannot enter
                name = t("not_eligible", text=name)
        focus = _say(name, _t(txt, 0x10, _EV_DESC[grid]))
        return _event.say("cups", "", focus, title)

    return _event.text                        # sliding between the three


# -- Order select: pick 3 of your 6 with the buttons --------------------------

ORDER_BUTTONS = items("order_buttons")
_ORDER_COUNT = 0x8480379C     # s32 number of player structs
_ORDER_PLAYERS = 0x848037A0   # structs of 0x4B20 bytes, side 0 first
_ORDER_LIMIT = {3: 155, 4: 80, 5: 50}   # combined levels, by rule (func_848015F8)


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
    rule = mem.u8(party.GAME_DATA + 1)
    if phase == 2:
        return _fill(txt, 0x12, 7, n03=_ORDER_LIMIT.get(rule, ""))
    if phase == 3:
        return _t(txt, 0x12, 8)
    if phase == 4 and d[0x16] < len(mons):
        return summary(txt, mons[d[0x16]], 0x12, 9, pp=True)
    if count == 0 or count > 6:
        return _t(txt, 0x12, 1 if rule in (0, 8) else 0)
    slot = d[0x0C + count - 1]
    name = party.mon_name(txt, mons[slot]) if slot < len(mons) else t("slot", number=slot + 1)
    return f"{count}: {name}"


def order_select_help(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Which button picks which of your Pokémon."""
    structs = _order_structs(mem)
    mine = next((s for s in structs if not s[2]), None)
    if mine is None:
        return None
    parts = [t("button_prefix", button=ORDER_BUTTONS[i], text=_level(txt, m))
             for i, m in enumerate(mine[1])]
    return ". ".join(parts)


def _order_opponents(txt: RomText, structs: list, mine: tuple) -> list[str]:
    """Each rival panel as the screen shows it: trainer name, then
    the six Pokémon with their levels."""
    parts = []
    for other in structs:
        if other is not mine and other[0][3] != mine[0][3] and other[1]:
            names = ", ".join(t("mon_level_short", name=party.mon_label(txt, m),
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


_TS_SLOTS = 0x8423E518      # 4 Game Boys of 0x14: +4 ID, +6 trainer name
_TS_SETS = 0x8423E578       # s16 number of registered sets
_TS_BOX = 0x2692            # list row: 0 own party, 13 rental, else GB box
_TS_NODE_NEXT = 0x4D24      # registered set: +0x4D10 ID, +0x4D12 name, +0x4D1E number
_TS_TITLE = (0x3B, 0x3C, 0x3C, 0x3C, 0x3C, 0x3C, 0x3C, 0x3D, 0x3E)   # D_84210D70
_team = Context()


def _ts_list_row(mem: N64Memory) -> tuple[Optional[int], int]:
    """(address of the list row under the cursor, column)."""
    row = mem.ptr(_TS_LIST + 0x140)
    col = mem.s16(_TS_LIST + 0x0C)
    steps = mem.s16(_TS_LIST + 0x0E)
    if row is None or col is None or steps is None or not (0 <= col < 3 and 0 <= steps < 8):
        return None, 0
    for _ in range(steps):
        row = mem.ptr(row + _TS_ROW_NEXT)
        if row is None:
            return None, 0
    return row, col


def _ts_list_entry(mem: N64Memory) -> Optional[int]:
    """Address of the list cell under the cursor."""
    row, col = _ts_list_row(mem)
    return None if row is None else row + col * _TS_ENTRY


def _ts_rule(mem: N64Memory, txt: RomText) -> str:
    rule = mem.u8(party.GAME_DATA + 1)
    return _t(txt, 0x1A, 0x3F + rule) if rule is not None and rule <= 8 else ""


def _ts_banner(mem: N64Memory, txt: RomText, registered: int = 0) -> str:
    """The title bar: select entry / register / check / delete."""
    if registered in (1, 2):
        return _t(txt, 0x1A, 0x38 + registered)
    return _t(txt, 0x1A, 0x38 if mem.u8(_TS_PARTY) == 1 else 0x37)


def _ts_party_head(mem: N64Memory, txt: RomText) -> str:
    """The label of the party panel: whose party it is, or how many
    Pokémon are in and that START enters with them."""
    d = mem.read(_TS_PARTY, 0x30)
    if d is None:
        return ""
    count = int.from_bytes(d[6:8], "big", signed=True)
    if mem.u8(party.GAME_DATA + 1) in (0, 8) and d[4] and 0 < count < 6:
        return ", ".join((_t(txt, 0x1A, 0x2A + count),
                          _t(txt, 0x1A, 0x32 if d[0] else 0x31), _t(txt, 0x1A, 0x33)))
    ident = int.from_bytes(d[0x1C:0x1E], "big")
    label = f"{_t(txt, 0x1A, 0x35 if d[0] else 0x34)} {_t(txt, 0x1A, 0x36)}"
    return f"{label}, {decode(d[0x1E:0x30])}, ID {ident:05d}"


def _ts_registered(mem: N64Memory, txt: RomText) -> str:
    """The registered set under the cursor: number, trainer, ID, Pokémon."""
    d = mem.read(_TS_REGISTERED, 0x28)
    if d is None:
        return ""
    node = int.from_bytes(d[0x24:0x28], "big")
    for _ in range(max(0, min(d[0x0D] - d[0x0C], 3))):
        node = mem.ptr(node + _TS_NODE_NEXT) or 0
    tail = mem.read(node + 0x4D10, 0x10) if mem.is_ptr(node) else None
    if tail is None:
        return f"{d[0x0D] + 1}"
    number = int.from_bytes(tail[0x0E:0x10], "big", signed=True) + 1
    mons = [m for m in (_ts_mon(mem, node + i * _TS_ENTRY) for i in range(6)) if m]
    if not mons:
        return f"{number}: {t('empty')}"
    names = ", ".join(t("mon_level_short", name=party.mon_label(txt, m), level=m.level)
                      for m in mons)
    ident = int.from_bytes(tail[0:2], "big")
    return _say(f"{number}: {decode(tail[2:0x0E])}, ID {ident:05d}", names)


def team_select(mem: N64Memory, txt: RomText) -> Optional[str]:
    global focused_mon
    if mem.s16(_TS_PANELS) is None:
        focused_mon = None
        _team.reset()
        return None

    # 1. Prompt box.
    if mem.s16(_TS_PROMPT_STATE) == 2 and mem.u32(_TS_PROMPT_PAD):
        pid = mem.s16(_TS_PROMPT_ID)
        cur = mem.s16(_TS_PROMPT_CURSOR) or 0
        options = _TS_PROMPT_OPTIONS.get(pid)
        if options:
            return _t(txt, 0x1A, options[cur]) if 0 <= cur < len(options) else ""
        if pid in (13, 14, 15):               # too many levels: both lines of the box
            return _say(_t(txt, 0x1A, 0x27), _t(txt, 0x1A, 0x28))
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
            number = f"{_t(txt, 6, 0x16)} {mon.species:03d} {party.species_name(txt, mon.species)}"
            return _say(number, summary(txt, mon, 0x1A, 5))
        return ""

    # 3. Where the Pokémon come from.
    if mem.s16(_TS_SOURCE_STATE) == 3:
        cur = mem.s16(_TS_SOURCE_CURSOR)
        focus = ""
        if cur is not None and 0 <= cur < 4:
            slot = mem.read(_TS_SLOTS + cur * 0x14, 0x14)
            name = decode(slot[6:0x14]) if slot else ""
            focus = t("game_boy", number=cur + 1)
            if name:
                focus = _say(focus, f"{name}, ID {int.from_bytes(slot[4:6], 'big'):05d}")
        elif cur == 4:
            sets = mem.s16(_TS_SETS)
            focus = _say(_t(txt, 0x1A, 0xE),
                         _fill(txt, 0x1A, 0xF, n02=sets) if sets is not None else "")
        elif cur == 5:
            focus = _t(txt, 0x1A, 0xC)
        return _team.say("source", _t(txt, 0x1A, 0xB), focus)

    # 4. Rental / Game Boy list.
    if mem.u8(_TS_LIST + 1) in (3, 7, 8, 9, 10):
        row, col = _ts_list_row(mem)
        box = mem.s16(row + _TS_BOX) if row else None
        status = _ts_party_head(mem, txt)
        if box is None:
            head = ""
        elif box == 0:
            head = _t(txt, 0x1A, 0x12)
        elif box == 13:
            head = _t(txt, 0x1A, 0x13)
        else:
            head = _fill(txt, 0x1A, 0x14, n01=box)
        same_list = isinstance(_team.key, tuple) and _team.key[:2] == ("list", box)
        head = status if same_list else _say(_ts_banner(mem, txt), head, status)
        focus = _ts_describe(txt, _ts_mon(mem, row + col * _TS_ENTRY) if row else None)
        return _team.say(("list", box, status), head, focus)

    # 5. The six party slots.
    if mem.u8(_TS_PARTY + 1) in (8, 12, 13):
        col = mem.s16(_TS_PARTY + 0x10) or 0
        row = mem.s16(_TS_PARTY + 0x12) or 0
        slot = col + row * 3
        focus = ""
        if 0 <= slot < 6:
            mon = _ts_mon(mem, _TS_PARTY + 0x30 + slot * _TS_ENTRY)
            focus = _ts_describe(txt, mon, t("slot_prefix", number=slot + 1))
        status = _ts_party_head(mem, txt)
        return _team.say(("party", status), _say(_ts_banner(mem, txt), status), focus)

    # 6. Registered teams.
    if mem.u8(_TS_REGISTERED + 1) in (2, 8):
        mode = mem.u8(_TS_REGISTERED) or 0
        head = _say(_ts_banner(mem, txt, mode), f"{_t(txt, 0x1A, 0xE)}, {_ts_rule(mem, txt)}",
                    _t(txt, 0x1A, 0x0F + mode) if mode in (1, 2) else "")
        return _team.say(("registered", mode), head, _ts_registered(mem, txt))

    # 7. Register / Check / Delete / Quit menu.
    if mem.s16(_TS_MENU_FLAG) == 1:
        cur = mem.s16(_TS_MENU_CURSOR)
        if cur is not None and 0 <= cur < 4:
            mode = mem.u8(party.GAME_DATA)
            title = _t(txt, 0x1A, _TS_TITLE[mode]) if mode is not None and mode < 9 else ""
            head = _say(title, f"{_ts_rule(mem, txt)} {_t(txt, 0x1A, 0x48)}",
                        _t(txt, 0x1A, 0x4D))
            return _team.say("menu", head, _t(txt, 0x1A, 0x49 + cur))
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
