"""
More menu readers: title, Game Pak select, Gallery, Kids Club, Victory
Palace, rules viewer and the menus shown after a battle.

Same contract as menus.py: return the highlighted text, "" when the
screen is loaded but nothing is focused, None when it isn't loaded.
"""

from typing import Optional

import party
from menus import Context, _fill, _say, _t
from n64 import N64Memory
from text import FILE_SPECIES, RomText, decode
from userdata import t

# -- Credits ------------------------------------------------------------------

_CREDITS_PAGE = 0x86A06214   # pointer to the page on screen: +5 lines, +8 list


def credits(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Each page of the staff roll as it comes up."""
    if mem.read(_CREDITS_PAGE, 4) is None:
        return None
    page = mem.ptr(_CREDITS_PAGE)
    head = mem.read(page, 0xC) if page else None
    if head is None:
        return ""
    lines = []
    first = int.from_bytes(head[8:12], "big")
    for i in range(min(head[5], 16)):
        entry = mem.read(first + i * 0xC, 8)
        if entry is None or int.from_bytes(entry[0:4], "big") == 2:   # 2 = gap
            continue
        raw = mem.read(int.from_bytes(entry[4:8], "big"), 64)
        if raw:
            lines.append(decode(raw))
    return ". ".join(line for line in lines if line)


# -- Title --------------------------------------------------------------------

_CONTROLLERS = 0x800A73C8   # gControllerBits: bit 0 = Controller 1 plugged in


def _no_controller(mem: N64Memory, txt: RomText) -> str:
    """The scrolling "Controller 1 is not connected" line."""
    bits = mem.u8(_CONTROLLERS)
    return _t(txt, 0x14, 0) if bits is not None and not bits & 1 else ""


def title(mem: N64Memory, txt: RomText) -> Optional[str]:
    ready = mem.s32(0x82100EC8)
    if ready is None:
        return None
    return _no_controller(mem, txt) or (t("title_screen") if ready == 1 else "")


def controller_message(mem: N64Memory, txt: RomText) -> Optional[str]:
    """The same warning in the opening scenes and the Kids Club games
    (fragments 17 and 2). None unless it is on screen."""
    if mem.read(0x86B0E5E0, 4) is None and mem.read(0x8780FA24, 4) is None:
        return None
    return _no_controller(mem, txt) or None


# -- Prizes: the message box of the award scenes (fragment 17) --------------------

_PRIZE_TEXT = 0x86B0F7C8    # the whole message being typed out
_PRIZE_BOX = 0x86B0EBE0     # pointer: +0 s32 step
_PRIZE_SCENE = 0x86B0EBDC   # pointer: +0x2EC species offered, +0x2F0 1 = YES
_TOWER_TEXT = 0x86B109C8    # Doduo / Dodrio Game Boy message
_TOWER_BOX = 0x86B10BE0     # +0 s32 step
_FAME_NAME = 0x86B0FA50     # pointer: +0 name shown, +0x90 s32 step


def _typed(mem: N64Memory, addr: int) -> str:
    raw = mem.cstring(addr, 0x100)
    return decode(raw) if raw else ""


def prize(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Messages after winning: the prize Pokémon and its Yes / No, the
    new Game Boy speed for the GB Tower, and the name of each Pokémon
    entering the Hall of Fame. None when no such box is up."""
    if mem.read(_PRIZE_TEXT, 1) is None:
        return None
    box = mem.ptr(_PRIZE_BOX)
    step = mem.s32(box) if box else None
    if step == 13:
        scene = mem.ptr(_PRIZE_SCENE)
        species = mem.s32(scene + 0x2EC) if scene else None
        yes = mem.s32(scene + 0x2F0) == 1 if scene else False
        name = party.species_name(txt, species) if species and 1 <= species <= 151 else ""
        return _say(_fill(txt, 30, 0xA5, n31=name), _t(txt, 30, 0xA2 if yes else 0xA3))
    if step is not None and (1 <= step <= 7 or step == 12):
        return _typed(mem, _PRIZE_TEXT) or None
    step = mem.s32(_TOWER_BOX)
    if step is not None and 1 <= step <= 5:
        return _typed(mem, _TOWER_TEXT) or None
    fame = mem.ptr(_FAME_NAME)
    if fame and mem.s32(fame + 0x90) == 1:
        return _typed(mem, fame) or None
    return None


# -- Menu Select message box (suspend data, missing pak...) ----------------------

def menu_select_message(mem: N64Memory, txt: RomText) -> Optional[str]:
    box = mem.read(0x82D0ABD0, 0x0C)
    if box is None or box[0] != 1:
        return None
    lines = [int.from_bytes(box[o:o + 2], "big", signed=True) for o in (8, 10)]
    return " ".join(_t(txt, 14, 0x32 + v) for v in lines if 0 <= v < 16)


# -- Game Pak select (GB Tower and Lab) and Transfer Pak errors ----------------

def pak_select(mem: N64Memory, txt: RomText) -> Optional[str]:
    cur = mem.s16(0x81304000)
    if cur is None:
        return None
    if not 0 <= cur < 4:
        return _t(txt, 31, 0x13)
    slot = mem.read(0x81303FA8 + cur * 0x16, 0x16)
    name = decode(slot[8:0x16]) if slot else ""
    status = _t(txt, 31, 0xE) if slot and slot[0] == 2 else name
    return t("controller", number=cur + 1) + f". {status}. {_t(txt, 31, 0x12)}"


def pak_error(mem: N64Memory, txt: RomText) -> Optional[str]:
    code = mem.s32(0x81100934)
    if code is None:
        return None
    return _t(txt, 13, code - 1) if 1 <= code <= txt.count(13) else ""


# -- Gallery main menu ---------------------------------------------------------

def gallery(mem: N64Memory, txt: RomText) -> Optional[str]:
    cur = mem.s32(0x83402E28)
    if cur is None:
        return None
    if not 0 <= cur < 7:
        return ""
    item = mem.read(0x833031B4 + cur * 0x18, 0x18)
    if item is None:
        return ""
    title_id = int.from_bytes(item[0x08:0x0A], "big")
    desc_id = int.from_bytes(item[0x0A:0x0C], "big")
    return f"{_t(txt, 44, title_id)}. {_t(txt, 44, desc_id)}"


# -- Kids Club -----------------------------------------------------------------

_KC = 0x8250A288
# Game id -> (title, first body line, last body line) in text file 29.
_KC_HELP = {
    1: (0x15, 0x16, 0x18), 2: (0x1A, 0x1B, 0x1C), 3: (0x23, 0x24, 0x26),
    5: (0x28, 0x29, 0x2A), 6: (0x2C, 0x2D, 0x2F), 9: (0x0C, 0x32, 0x33),
    13: (0x3E, 0x3F, 0x41), 15: (0x44, 0x45, 0x48), 16: (0x4A, 0x4B, 0x4D),
}


def kids_club(mem: N64Memory, txt: RomText) -> Optional[str]:
    phase = mem.s16(0x8250A26C)
    d = mem.read(_KC, 10)
    if phase is None or d is None:
        return None
    mode, row, wins, game, level = (
        int.from_bytes(d[o:o + 2], "big", signed=True) for o in range(0, 10, 2))
    if phase == 1:
        return _t(txt, 29, 0x10 if mode == 1 else 0x11)
    if phase == 2:
        return f"{_t(txt, 29, 0)} " + t("done" if row == 1 else "join")
    if phase == 3:
        return f"{_t(txt, 29, 0x12)} {wins}"
    if phase == 4:
        first = 3 if (mem.u16(0x82508AF0) or 0) & 1 else 4
        return f"{_t(txt, 29, 2)}: {_t(txt, 29, first + level)}"
    if phase in (5, 6) and 0 <= game < 9:
        return _t(txt, 29, 7 + game)
    return ""


def kids_game(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Inside a mini-game: pause menu and the instruction screen."""
    paused = mem.u16(0x8780FC94)
    if paused is None:
        return None
    if paused == 1:
        cur = mem.s8(0x8780FC5C) or 0
        return _t(txt, 29, 0x54 if cur == 0 else 0x53)
    if mem.s32(0x8780FC70):                   # after the game
        cur = mem.s8(0x8780FC5C) or 0
        if mem.u8(0x8780FC4C):
            options = (0x51, 0x53)
        elif mem.s16(0x8780FA2A):
            options = (0x54, 0x55, 0x53)
        else:
            options = (0x51, 0x52, 0x53)
        return _t(txt, 29, options[cur]) if 0 <= cur < len(options) else ""
    if mem.s32(0x8780FC6C):                   # HYPER level unlocked
        return _say(_t(txt, 29, 0x57), _t(txt, 29, 0x58))
    if mem.s32(0x8780FC74):
        return _t(txt, 29, 0x56)
    if mem.s32(0x8780FC40) == 1:
        game = mem.s16(0x87806338)
        if game in _KC_HELP:
            head, first, last = _KC_HELP[game]
            body = " ".join(_t(txt, 29, i) for i in range(first, last + 1))
            return f"{_t(txt, 29, head)}. {body}"
    return ""


# -- Victory Palace --------------------------------------------------------------

_HOF_SAVE = 0x800AE504      # D_800AE4E8[2].unk_04: the save data in RAM
_HOF_RECORDS = 0xDC2        # one record of 0x1A per species
_GB_CHARS = 0x80073030      # D_80073030: Game Boy character -> game text
_DEFAULT_NAME = 0x800AC894  # D_800AC890[1]: the name rental Pokémon carry


def _gb_text(mem: N64Memory, raw: bytes) -> str:
    """A name as the save file keeps it (func_80021A90)."""
    table = mem.read(_GB_CHARS, 0x100)
    out = bytearray()
    for b in raw[:10]:
        if b == 0x50:
            break
        if b == 0x5D:
            out += _default_name(mem)
        elif table:
            out.append(table[b])
    return decode(bytes(out))


def _default_name(mem: N64Memory) -> bytes:
    addr = mem.ptr(_DEFAULT_NAME)
    return (mem.cstring(addr, 16) or b"") if addr else b""


def _hof_record(mem: N64Memory, species: int) -> Optional[tuple]:
    """(cup byte, level, ID, name, OT) of a statue; () when the Pokémon
    has none; None when the save data cannot be read."""
    save = mem.ptr(_HOF_SAVE)
    d = mem.read(save + _HOF_RECORDS + (species - 1) * 0x1A, 0x1A) if save else None
    if d is None:
        return None
    if not d[0]:
        return ()
    return (d[0], d[1], int.from_bytes(d[2:4], "big"),
            _gb_text(mem, d[4:15]), _gb_text(mem, d[15:26]))


def victory_palace(mem: N64Memory, txt: RomText) -> Optional[str]:
    index = mem.s16(0x82607B54)
    if index is None:
        return None
    if mem.s16(0x82608544) == 1:              # all statues: the closing panel
        return _say(_t(txt, 31, 6), _fill(txt, 31, 5, n03=mem.u16(0x8267E4EA) or 0))
    count = mem.s32(0x8267E4F0)
    number = index % count + 1 if count and count > 0 else index + 1
    if not 1 <= number <= 151:
        return ""
    name = txt.get(FILE_SPECIES, number - 1) or ""
    record = _hof_record(mem, number)
    if mem.s16(0x82608542) == 1 and record:   # the plate of this statue
        cup, level, ident, nick, trainer = record
        won = _t(txt, 31, ((cup & 0x7F) - 1) % 7 + 7)
        if cup & 0x80:
            won = f"{won} {t('round_2')}"
        default = decode(_default_name(mem))
        rental = _t(txt, 31, 3) if ident == 0 and trainer == default else ""
        return _say(f"{_t(txt, 31, 0)} {nick}", f"{_t(txt, 31, 1)} {level}",
                    f"{_t(txt, 31, 2)} {trainer}", f"ID {ident:05d}", rental,
                    f"{_t(txt, 31, 4)}: {won}")
    text = f"{number}: {name}"
    if record == ():
        text = f"{text}, {t('no_statue')}"
    if (mem.s16(0x8267E4E8) == 1 and mem.s16(0x82608552) == 2
            and mem.s16(0x82608550) == 5):    # blinking under a complete hall
        text = _say(text, _t(txt, 31, 0x14))
    return text


# -- Rules viewer ------------------------------------------------------------------

_RULE_ALIAS = {29: 6, 30: 0xE, 31: 0x10, 32: 0x13, 33: 0x1A, 34: 0x1F,
               35: 0x21, 36: 0x18, 37: 8, 38: 0x22}
_RULE_NO_DESC = (7, 11, 14, 19, 24)


def _rule_title(txt: RomText, rule: int) -> str:
    return _t(txt, 0x20, _RULE_ALIAS.get(rule, rule + 4))


def _rule_desc(txt: RomText, rule: int) -> str:
    if rule in _RULE_NO_DESC:
        return ""
    return _t(txt, 0x20, 0x23 + rule - sum(1 for r in _RULE_NO_DESC if r < rule))


_RULE_RULES = (0x4A, 0x4D, 0x4C, 0x4B, 0x4E, 0x4F, 0x50, 0x47, 0x48)   # func_83000418
_RULE_VIEW = 0x83079E70     # qualifying Pokémon: +0 step, +6 count, +8 top row, +0x10 row
_rules = Context()
_rule_rows: tuple = (None, "")


def _rule_mode(mode: Optional[int]) -> int:
    """Text index of the game mode in the banner (func_830003A4)."""
    if mode is None:
        return -1
    return {0: 0x45, 7: 0x47, 8: 0x48, 10: 0x49}.get(mode, 0x46 if 1 <= mode <= 6 else -1)


def _rule_panels(mem: N64Memory, txt: RomText, node: Optional[int], rows: int) -> str:
    """Rows of six Pokémon: blue panels qualify, red ones do not."""
    out = []
    for _ in range(rows):
        d = mem.read(node, 0x1C) if node else None
        if d is None:
            break
        blue, red = [], []
        for i in range(6):
            species = int.from_bytes(d[i * 4:i * 4 + 2], "big")
            if 1 <= species <= 151:
                side = blue if d[i * 4 + 3] else red
                side.append(txt.get(FILE_SPECIES, species - 1) or "")
        out.append(_say(t("panels_blue", names=", ".join(blue)) if blue else "",
                        t("panels_red", names=", ".join(red)) if red else ""))
        node = int.from_bytes(d[0x18:0x1C], "big")
    return _say(*out)


def _rule_view(mem: N64Memory, txt: RomText, view: bytes) -> str:
    """The qualifying Pokémon list: all five rows when it opens, then
    the row that scrolls in."""
    global _rule_rows
    top = int.from_bytes(view[8:10], "big", signed=True)
    node = int.from_bytes(view[0x10:0x14], "big")
    last = _rule_rows[0]
    if top != last:
        if last is not None and top == last + 1:
            for _ in range(4):
                node = mem.ptr(node + 0x18) or 0
            text = _rule_panels(mem, txt, node, 1)
        elif last is not None and top == last - 1:
            text = _rule_panels(mem, txt, node, 1)
        else:
            text = _rule_panels(mem, txt, node, 5)
        _rule_rows = (top, text)
    count = int.from_bytes(view[6:8], "big", signed=True)
    return _rules.say("panels", _fill(txt, 0x20, 3, n03=count), _rule_rows[1])


def rules(mem: N64Memory, txt: RomText) -> Optional[str]:
    global _rule_rows
    state = mem.s32(0x83003C80)
    if state is None:
        _rules.reset()
        _rule_rows = (None, "")
        return None
    view = mem.read(_RULE_VIEW, 0x14)
    if view and int.from_bytes(view[0:2], "big") in (1, 2, 3):
        return _rule_view(mem, txt, view)
    _rule_rows = (None, "")
    if mem.s16(0x83003EE0) in (1, 2):         # the "More detail" box
        rule = mem.s16(0x83003EE4)
        if rule is not None and 0 <= rule < 39:
            return _rule_desc(txt, rule) or _rule_title(txt, rule)
    cur = mem.s16(0x83003CA6)
    count = mem.s16(0x83003CA4)
    ids = mem.ptr(0x83003CA0)
    if cur is None or count is None or ids is None or not 0 <= cur < count:
        return ""
    rule = mem.s16(ids + cur * 2)
    if rule is None or not 0 <= rule < 39:
        return ""
    mode = _rule_mode(mem.u8(party.GAME_DATA))
    banner = _fill(txt, 0x20, 0, n38=_t(txt, 0x20, mode)) if mode >= 0 else ""
    kind = mem.u8(party.GAME_DATA + 1)
    name = ""
    if kind == 0:
        name = _t(txt, 0x20, 0x4A)
    elif kind is not None and kind <= 8:
        name = _fill(txt, 0x20, 1, n39=_t(txt, 0x20, _RULE_RULES[kind]))
    head = _say(banner, name, _t(txt, 0x20, 2))
    return _rules.say("list", head, _rule_title(txt, rule))


# -- After a battle: continue / save / quit ----------------------------------------

_PB_INFO = 0x84B2665C
_PB_CHOICE = 0x84B26664   # 8-byte boxes: the decomp names it unk_28, it is at +0x24
_PB_OPTIONS = {
    1: (0x2A, 0x2B), 2: (0x2A, 0x2B),
    3: (0x2D, 0x2E, 0x2F, 0x30, 0x31),
    4: (0x2F, 0x32, 0x31),
    5: (0x33, 0x34, 0x31),
    6: (0x35, 0x31),
    10: (0x3C, 0x3D),
}
_PB_TITLE = {1: 0x29, 2: 0x29, 10: 0x3B}


def post_battle_intro(mem: N64Memory, txt: RomText) -> str:
    """The banner of this screen: cup, ball and battle number, or the
    gym and who is next. Said once when the screen opens."""
    d = mem.read(party.GAME_DATA, 4)
    if d is None or mem.read(_PB_INFO, 6) is None:
        return ""
    mode, stage, battle = d[0], d[2], d[3]
    if mode == 7:                       # Gym Leader Castle
        if stage > 9:
            return ""
        parts = [f"{_t(txt, 0x1B, 0x13 + stage)} {_t(txt, 0x1B, 0x36)}"]
        if stage == 8:
            parts.append(f"{_t(txt, 0x1B, 0x1B)} {battle}")
        elif stage < 8 and battle < 4:
            parts.append(f"{_t(txt, 0x1B, 0x37)} {battle}")
        elif stage < 8:
            parts.append(_t(txt, 0x1B, 0x1D + stage))
        return ". ".join(parts)
    if not 1 <= mode <= 6 or not 1 <= battle <= 8:
        return ""
    parts = [_t(txt, 0x1B, mode - 1)]
    if mode in (3, 6) and stage < 4:
        parts.append(_t(txt, 0x1B, 7 + stage))
    parts.append(_t(txt, 0x1B, 0xA + battle))
    left = mem.u8(party.GAME_DATA + 0x11F3)
    if left is not None:
        parts.append(f"{_t(txt, 0x1B, 0x2C)} {left}")
    return ". ".join(parts)


def post_battle(mem: N64Memory, txt: RomText) -> Optional[str]:
    info = mem.read(_PB_INFO, 6)
    choice = mem.read(_PB_CHOICE, 6)
    if info is None or choice is None:
        return None
    for box in (choice, info):
        state, menu = box[0], box[1]
        cur = int.from_bytes(box[4:6], "big", signed=True)
        options = _PB_OPTIONS.get(menu)
        if state == 3 and options and 0 <= cur < len(options):
            head = f"{_t(txt, 0x1B, _PB_TITLE[menu])} " if menu in _PB_TITLE else ""
            return f"{head}{_t(txt, 0x1B, options[cur])}"
    return ""
