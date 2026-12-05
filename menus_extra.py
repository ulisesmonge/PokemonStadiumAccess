"""
More menu readers: title, Game Pak select, Gallery, Kids Club, Victory
Palace, rules viewer and the menus shown after a battle.

Same contract as menus.py: return the highlighted text, "" when the
screen is loaded but nothing is focused, None when it isn't loaded.
"""

from typing import Optional

from menus import _t
from n64 import N64Memory
from text import FILE_SPECIES, RomText, decode
from userdata import t

# -- Title --------------------------------------------------------------------

def title(mem: N64Memory, txt: RomText) -> Optional[str]:
    ready = mem.s32(0x82100EC8)
    if ready is None:
        return None
    return t("title_screen") if ready == 1 else ""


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
    if mem.s32(0x8780FC40) == 1:
        game = mem.s16(0x87806338)
        if game in _KC_HELP:
            head, first, last = _KC_HELP[game]
            body = " ".join(_t(txt, 29, i) for i in range(first, last + 1))
            return f"{_t(txt, 29, head)}. {body}"
    return ""


# -- Victory Palace --------------------------------------------------------------

def victory_palace(mem: N64Memory, txt: RomText) -> Optional[str]:
    index = mem.s16(0x82607B54)
    if index is None:
        return None
    if mem.s16(0x82608544) == 1:
        return _t(txt, 31, 6)
    if not 0 <= index < 151:
        return ""
    name = txt.get(FILE_SPECIES, index) or ""
    panel = f". {_t(txt, 31, 4)}" if mem.s16(0x82608542) == 1 else ""
    return f"{index + 1}: {name}{panel}"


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


def rules(mem: N64Memory, txt: RomText) -> Optional[str]:
    state = mem.s32(0x83003C80)
    if state is None:
        return None
    if mem.s16(0x83003EE0) == 2:
        rule = mem.s16(0x83003EE4)
        if rule is not None and 0 <= rule < 39:
            return _rule_desc(txt, rule) or _rule_title(txt, rule)
    cur = mem.s16(0x83003CA6)
    count = mem.s16(0x83003CA4)
    ids = mem.ptr(0x83003CA0)
    if cur is None or count is None or ids is None or not 0 <= cur < count:
        return ""
    rule = mem.s16(ids + cur * 2)
    return _rule_title(txt, rule) if rule is not None and 0 <= rule < 39 else ""


# -- After a battle: continue / save / quit ----------------------------------------

_PB_INFO = 0x84B2665C
_PB_CHOICE = 0x84B26668
_PB_OPTIONS = {
    1: (0x2A, 0x2B), 2: (0x2A, 0x2B),
    3: (0x2D, 0x2E, 0x2F, 0x30, 0x31),
    4: (0x2F, 0x32, 0x31),
    5: (0x33, 0x34, 0x31),
    6: (0x35, 0x31),
    10: (0x3C, 0x3D),
}
_PB_TITLE = {1: 0x29, 2: 0x29, 10: 0x3B}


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
