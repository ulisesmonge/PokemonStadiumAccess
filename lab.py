"""
Pokémon Lab readers.

Unlike the other screens, the Lab builds its menus as widget trees in a
memory pool created per screen, so there are no fixed cursor addresses
(except the Pokédex). The screen's root struct is the first allocation
of the newest pool; cursors are reached by following pointers from it.

Layouts from pret/pokestadium: src/memory.h, src/fragments/22, 23, 26, 28.
"""

from typing import Optional

import party
from menus import _t
from n64 import N64Memory
from text import FILE_SPECIES, RomText, decode
from userdata import t

_LIST_HEAD = 0x800A60D8      # gMainPool.listHeadL: newest block header
_HUB = 0x88000000            # fragment 22
_PC = 0x88200000             # fragment 23
_DEX_ROOT = 0x88826940       # fragment 28, static root pointer

# Hub grid cursor -> description in text file 0.
_HUB_DESC = {4: 0, 5: 1, 6: 2, 7: 3, 3: 4}

_sticky_key: object = None
_sticky_base = ""


def _with_message(key: object, focus: str, message: str) -> str:
    """Focus text, replaced by a message box that appeared after the
    cursor last moved (so an old message doesn't mask new focus)."""
    global _sticky_key, _sticky_base
    if key != _sticky_key:
        _sticky_key, _sticky_base = key, message
        return focus
    return message if message and message != _sticky_base else focus


def _root(mem: N64Memory) -> Optional[int]:
    """First allocation of the newest memory pool."""
    block = mem.ptr(_LIST_HEAD)
    for _ in range(64):
        if block is None:
            return None
        pool = block + 0x10
        if mem.u32(pool + 0x20) == pool + 0x28:
            return pool + 0x30
        block = mem.ptr(block)
    return None


def _string_at(mem: N64Memory, pointer_addr: int) -> str:
    target = mem.ptr(pointer_addr)
    raw = mem.cstring(target, 256) if target else None
    return decode(raw) if raw else ""


def _list_cursor(mem: N64Memory, widget: Optional[int], limit: int) -> Optional[int]:
    if widget is None:
        return None
    cur = mem.s32(widget + 0x38)
    return cur if cur is not None and 0 <= cur < limit else None


def hub(mem: N64Memory, txt: RomText) -> Optional[str]:
    if not mem.frag_loaded(_HUB) or mem.frag_loaded(_PC) or mem.frag_loaded(_DEX_ROOT):
        return None
    root = _root(mem)
    grid = mem.ptr(root + 0x3C) if root else None
    cur = mem.s32(grid + 0x24) if grid else None
    if cur not in _HUB_DESC:
        return ""
    box = mem.ptr(root + 0x34)
    message = _string_at(mem, box + 0x2C) if box else ""
    return _with_message(("hub", cur), _t(txt, 0, _HUB_DESC[cur]), message)


def pc_menu(mem: N64Memory, txt: RomText) -> Optional[str]:
    if not mem.frag_loaded(_PC):
        return None
    root = _root(mem)
    panel = mem.ptr(root + 0x30) if root else None
    widget = mem.ptr(panel + 0x30) if panel else None
    cur = _list_cursor(mem, widget, 4)
    if cur is not None:
        desc = mem.ptr(widget + 0x2C)
        if desc and mem.s32(desc + 8) == 4:
            return f"{_t(txt, 1, 2 + cur)}. {_t(txt, 1, 6 + cur)}"
    return _pc_pokemon(mem, txt, root) if root else ""


def _pc_pokemon(mem: N64Memory, txt: RomText, root: int) -> str:
    """PC > Pokémon: two list panes whose items are Pokémon structs."""
    panel = mem.ptr(root + 0x2C)
    if panel is None:
        return ""
    for off in (0x38, 0x3C):
        pane = mem.ptr(panel + off)
        if pane is None or not mem.u16(pane + 0x2A):
            continue
        desc = mem.ptr(pane + 0x2C)
        items = mem.ptr(desc) if desc else None
        count = mem.s32(desc + 8) if desc else None
        cur = mem.s32(pane + 0x38)
        if items is None or cur is None or count is None or not 0 <= cur < count <= 240:
            continue
        mon_addr = mem.ptr(items + cur * 4)
        mon = party.read_mon(mem, mon_addr) if mon_addr else None
        if mon and mon.valid:
            return t("mon_level", name=party.mon_name(txt, mon), level=mon.level)
    return ""


def pokedex(mem: N64Memory, txt: RomText) -> Optional[str]:
    if not mem.frag_loaded(_DEX_ROOT):
        return None
    root = mem.ptr(_DEX_ROOT)
    if root is None:
        return ""
    species = _dex_species(mem, root)
    name = (txt.get(FILE_SPECIES, species - 1) or "") if species else ""

    menu_holder = mem.ptr(root + 0x40)
    menu = mem.ptr(menu_holder + 0x34) if menu_holder else None
    if menu and mem.u16(menu + 0x2A) == 1:
        cur = _list_cursor(mem, menu, 4)
        if cur is not None:
            return f"{name}. {_t(txt, 8, 3 + cur)}"

    page = mem.ptr(root + 0x50)
    flags = mem.u16(page + 0x28) if page else None
    if flags is not None and not flags & 0x100:
        holder = mem.ptr(root + 0x48)
        box = mem.ptr(holder + 0x2C) if holder else None
        entry = _string_at(mem, box + 0x40) if box else ""
        if entry:
            return f"{name}. {entry}"
    return f"{species}: {name}" if species else ""


def _dex_species(mem: N64Memory, root: int) -> Optional[int]:
    holder = mem.ptr(root + 0x38)
    widget = mem.ptr(holder + 0x2C) if holder else None
    cur = _list_cursor(mem, widget, 151)
    desc = mem.ptr(widget + 0x2C) if cur is not None else None
    items = mem.ptr(desc) if desc else None
    item = mem.ptr(items + cur * 4) if items else None
    species = mem.u8(item) if item else None
    return species if species and 1 <= species <= 151 else None
