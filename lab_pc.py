"""
Pokémon Lab PC sub-screens: Pokémon, Items, BOXes and List.

Each sub-screen is a widget tree in its own memory pool (see lab.py);
the root struct is the tree's top node. Instead of following fixed
pointer chains, the tree is walked the way the game draws it
(func_88500828) and every node is recognised by its draw function or
its list item callback. What gets spoken is what the topmost window
shows: its labels, the highlighted list entry and its panels.

Layouts from pret/pokestadium: src/fragments/23 (Pokémon, Items,
BOXes), 24 (List), 26 (widgets), 27 (summary), 29 (yes/no box).
Nothing here has been checked against the running game yet.
"""

import time
from dataclasses import dataclass, field
from typing import Callable, Optional

import lab
import party
from menus import _PLACEHOLDER, _t, mon_moves
from n64 import N64Memory
from text import FILE_ITEMS, RomText, decode
from userdata import t

_FRAG_PC = 0x88200000        # fragment 23
_FRAG_LIST = 0x88300000      # fragment 24
_FRAG_WIDGETS = 0x88500000   # fragment 26

# Node header (unk_func_88001300_000, 0x2C bytes).
_CHILD, _NEXT, _X, _DRAW, _INPUT, _FLAGS, _STATE = 0x04, 0x08, 0x10, 0x18, 0x20, 0x28, 0x2A

# Input handlers that identify a screen.
_SCREENS = {
    0x88205DD0: "boxes",     # func_88205DD0, on the root itself
    0x8820AF78: "pokemon",   # func_8820AF78
    0x882135D4: "items",     # func_882135D4
    0x88305DA8: "list",      # func_88305DA8
}
_SUMMARY_INPUT = 0x886056D4  # func_886056D4, fragment 27

# Draw functions.
_WINDOW = 0x885023F4
_SWITCHER = 0x885009E8
_FADE = 0x8850318C
_LABEL = 0x8850882C
_TYPEWRITER = 0x88505EF4
_TITLE = 0x88509E8C
_LISTS = (0x88506438, 0x8850734C)
_INSERT_LIST = 0x88215D18    # list with a gap where the Pokémon will go
_BOX_HEADER = 0x88203A20
_PANE_HEADER = 0x88208CE4
_MON_PANEL = 0x8820938C
_COUNT = 0x8821738C
_ITEM_HEADER = 0x8820CC30
_QUANTITY = 0x8820E850
_ITEM_BOX_NAME = 0x8820ED14
_PAGE = 0x88302E04

_MOVE_TABLE = 0x80072B00     # D_80072B00: 6 bytes per move
_KEY_ITEMS = frozenset((
    0x05, 0x06, 0x08, 0x09, 0x1F, 0x29, 0x2A, 0x2B, 0x2D, 0x30, 0x3F, 0x40,
    0x45, 0x46, 0x47, 0x48, 0x49, 0x4A, 0x4C, 0x4D, 0x4E,
    0xC4, 0xC5, 0xC6, 0xC7, 0xC8))    # func_8002F1C0: drawn without a count

_BASE_SECONDS = 2.0          # windows opening this soon belong to the screen
_MEMO_SECONDS = 0.01
_MAX_NODES = 3000


@dataclass
class _El:
    kind: str                 # label, header, panel, list
    key: object
    texts: list[str]
    chain: tuple[int, ...]    # enclosing open windows, outermost first
    x: int = 0
    state: int = 0
    sig: object = None


@dataclass
class _Tree:
    screen: Optional[str] = None
    els: list[_El] = field(default_factory=list)
    windows: list[int] = field(default_factory=list)


# -- small readers --------------------------------------------------------------

def _clean(raw: Optional[bytes]) -> str:
    if not raw:
        return ""
    return " ".join(_PLACEHOLDER.sub("", decode(raw)).split())


def _str(mem: N64Memory, addr: Optional[int], limit: int = 256) -> str:
    return _clean(mem.cstring(addr, limit)) if addr else ""


def _lab(txt: RomText, file_no: int, index: int) -> str:
    return _t(txt, file_no, index).rstrip("/").strip()


def _count(count: Optional[int], total: Optional[int]) -> str:
    if count is None or total is None:
        return ""
    return t("lab_pc_count", count=count, total=total)


def _mon(mem: N64Memory, addr: Optional[int]) -> Optional[party.Mon]:
    mon = party.read_mon(mem, addr) if addr else None
    return mon if mon and 0 < mon.species < 0x98 else None


def _mon_level(mem: N64Memory, txt: RomText, addr: Optional[int]) -> str:
    mon = _mon(mem, addr)
    if mon is None:
        return ""
    return t("mon_level", name=party.mon_name(txt, mon), level=mon.level)


def _item(txt: RomText, item_id: Optional[int], count: Optional[int]) -> str:
    if not item_id:
        return ""
    name = txt.get(FILE_ITEMS, item_id - 1) or ""
    if not name or item_id in _KEY_ITEMS or count is None:
        return name
    return t("lab_pc_item_count", name=name, count=count)


# -- list item callbacks --------------------------------------------------------
# (mem, txt, item address, index, list node) -> text or texts

def _it_mon(mem, txt, it, i, node):
    return _mon_level(mem, txt, it)


def _it_box_mon(mem, txt, it, i, node):
    return _mon_level(mem, txt, mem.ptr(it))


def _it_box(mem, txt, it, i, node):
    count = mem.s32(it + 0x690)
    name = f"{_lab(txt, 4, 0x31)} {i + 1}"
    return name if count is None else f"{name}, {count}"


def _it_place(mem, txt, it, i, node):
    name = _lab(txt, 2, 0x18 + i)
    sub = mem.ptr(it)
    if mem.s32(it + 8) == 1 and sub:
        return ", ".join(p for p in (name, _count(mem.s32(sub + 0xC), mem.s32(sub + 8))) if p)
    return name


def _it_place_box(mem, txt, it, i, node):
    name = f"{_lab(txt, 2, 0x41)} {i + 1}"
    return ", ".join(p for p in (name, _count(mem.s32(it + 0xC), mem.s32(it + 8))) if p)


def _it_item(mem, txt, it, i, node):
    return _item(txt, mem.u8(it), mem.u8(it + 1))


def _it_string(mem, txt, it, i, node):
    text = _str(mem, it)
    if text and text.isprintable():
        return text
    return _str(mem, mem.ptr(it))


def _it_item_box(mem, txt, it, i, node):
    ident = mem.s32(it + 4)
    parts = [f"{_lab(txt, 3, 0x14)} {_str(mem, it + 8, 32)}"]
    if ident is not None:
        parts.append(f"{_lab(txt, 3, 0x15)} {ident % 100000:05d}")
    return ", ".join(parts)


def _it_move(mem, txt, it, i, node):
    move = mem.u8(it)
    return party.move_name(txt, move) if move else ""


def _it_numbered_move(mem, txt, it, i, node):
    move = mem.u8(it)
    return f"{i + 1}, {party.move_name(txt, move)}" if move else str(i + 1)


def _it_numbered_type(mem, txt, it, i, node):
    holder = mem.ptr(it + 4)
    type_id = mem.s32(holder) if holder else None
    name = party.type_name(txt, type_id) if type_id is not None and type_id >= 0 else ""
    return f"{i + 1}, {name}" if name else str(i + 1)


def _it_list_box(mem, txt, it, i, node):
    return f"{_lab(txt, 5, 0x5F)} {i + 1}"


def _it_list_place(mem, txt, it, i, node):
    return _lab(txt, 5, 0x3B + i)


def _it_list_item(mem, txt, it, i, node):
    pair, where = mem.ptr(it), mem.ptr(it + 4)
    if pair is None:
        return ""
    place = mem.u8(where) if where else None
    place_name = _lab(txt, 5, {0x12: 0x51, 0x22: 0x50}.get(place, 0x4F))
    return ", ".join(p for p in (_item(txt, mem.u8(pair), mem.u8(pair + 1)), place_name) if p)


def _it_row(mem, txt, it, i, node):
    """A row of the List: number and species, then the page's columns."""
    base = it + 8                      # Pokémon struct inside the row
    mon = _mon(mem, base)
    if mon is None:
        return ""
    head = f"{i + 1}, {party.species_name(txt, mon.species)}"
    panel = mem.ptr(node + 0x70)
    page = mem.s32(panel + 0xCD0) if panel else None
    table = mem.ptr(panel + 0xCD4) if panel else None
    if table is None or page is None or not 0 <= page < 8:
        return head
    first, last = mem.s32(table + page * 4), mem.s32(table + page * 4 + 4)
    if first is None or not 0 <= first < 16:
        return head
    if last is None or not first < last <= 16:
        last = 16
    cols = []
    for col in range(first, min(last, first + 6)):
        value = _row_value(mem, txt, it, mon, col)
        if value:
            cols.append(f"{_lab(txt, 5, 4 + col)} {value}")
    return [head, ", ".join(cols)]


def _row_value(mem: N64Memory, txt: RomText, it: int, mon: party.Mon, col: int) -> str:
    base = it + 8
    if col == 0:
        return mon.nickname
    if col == 1:
        ident = mem.u16(base + 0x0E)
        return "" if ident is None else f"{ident:05d}"
    if col == 2:
        return _clean((mem.read(base + 0x3B, 11) or b"").split(b"\0")[0])
    if col == 3:
        area = mem.ptr(it)
        kind = mem.s32(area) if area else None
        number = (mem.s32(area + 4) or 0) + 1 if area else 0
        if kind == 32:
            return _lab(txt, 5, 0x14)
        if kind in (33, 17):
            return f"{_lab(txt, 5, 0x15 if kind == 33 else 0x16)} {number}"
        return ""
    if col in (4, 5):
        if col == 5 and mon.types[0] == mon.types[1]:
            return ""
        return party.type_name(txt, mon.types[col - 4])
    if 6 <= col <= 9:
        move = mon.moves[col - 6]
        return party.move_name(txt, move) if move else ""
    if col == 10:
        return str(mon.level)
    if col == 11:
        return str(mon.max_hp)
    return str(mon.stats[col - 12]) if col - 12 < len(mon.stats) else ""


_ITEM_READERS: dict[int, Callable] = {
    0x88207354: _it_mon,            # Pokémon panes
    0x88201488: _it_box_mon,        # BOX contents grid
    0x88203538: _it_box,            # BOX lists
    0x8820660C: _it_place,          # PARTY / GB BOXes / 64 BOXes
    0x8820634C: _it_place_box,      # BOX 1..12 of the chooser
    0x8820DF38: _it_item,           # item lists
    0x8820D7C8: _it_string,
    0x8820EFD8: _it_item_box,       # item boxes: name and ID
    0x88900020: _it_string,         # yes/no box (fragment 29)
    0x88304850: _it_row,            # the List itself
    0x88309160: _it_move,
    0x88309C38: _it_list_box,
    0x88312B10: _it_list_box,
    0x8830AADC: _it_list_place,
    0x88312C7C: _it_list_place,
    0x8830BA1C: _it_string,
    0x8830C150: _it_string,
    0x88313F24: _it_string,
    0x8830E090: _it_numbered_type,
    0x8830F5DC: _it_numbered_move,
    0x88310CA4: _it_list_item,
}


# -- widgets --------------------------------------------------------------------

def _list_el(mem, txt, fns, node, draw, state, chain, x) -> Optional[_El]:
    """The highlighted entry of a focused list widget."""
    if not state & 0x101:
        return None
    desc = mem.ptr(node + 0x2C)
    cur = mem.s32(node + 0x38)
    items = mem.ptr(desc) if desc else None
    count = mem.s32(desc + 8) if desc else None
    if cur is None or count is None or not 0 <= count <= 4096:
        return None
    el = _El("list", node, [], chain, x, state, (node, cur))
    if fns.get(draw) == _INSERT_LIST:
        el.texts = [t("lab_pc_slot", number=cur + 1, total=count + 1)]
        return el
    if items is None or not 0 <= cur < count:
        return el
    if mem.s32(node + 0x30):
        it = items + cur * (mem.s32(desc + 0xC) or 0)
    else:
        it = mem.ptr(items + cur * 4)
    flag_base = mem.ptr(node + 0x34)
    flags = (mem.u16(flag_base + cur * 2) or 0) if flag_base else 0
    reader = _ITEM_READERS.get(fns.get(mem.u32(node + 0x40)), _it_string)
    found = reader(mem, txt, it, cur, node) if it and not flags & 0x100 else ""
    texts = [s for s in ([found] if isinstance(found, str) else found) if s]
    if not texts:
        texts = [t("lab_pc_empty")]
    elif flags & 4:
        texts[0] = t("move_unavailable", text=texts[0])
    elif flags & 2:
        texts[0] = t("lab_pc_marked", text=texts[0])
    el.texts = texts
    return el


def _widget_text(mem, txt, kind, node) -> tuple[str, str]:
    """(element kind, text) of a known non-list widget."""
    if kind == _LABEL:
        return "label", _str(mem, mem.ptr(node + 0x40))
    if kind in (_TYPEWRITER, _TITLE):
        return "label", _str(mem, mem.ptr(node + 0x2C))
    if kind == _BOX_HEADER:
        return "header", _lab(txt, 4, 0x0C if mem.s32(node + 0x30) else 0x0B)
    if kind == _PANE_HEADER:
        which, number = mem.s32(node + 0x34), mem.s32(node + 0x38)
        if which is None or not 0 <= which < 4 or number is None or number == -1:
            return "header", ""
        name = _lab(txt, 2, (0x27, 0x42, 0x43, 0x40)[which])
        return "header", f"{name} {number + 1}" if which in (1, 2) else name
    if kind == _ITEM_HEADER:
        table, index = mem.ptr(node + 0x38), mem.s32(node + 0x34)
        if table is None or index is None or not 0 <= index < 64:
            return "header", ""
        return "header", _str(mem, mem.ptr(table + index * 4))
    if kind == _MON_PANEL:
        return "panel", _mon_panel(mem, txt, mem.ptr(node + 0x2C))
    if kind == _COUNT:
        widget = mem.ptr(node + 0x2C)
        desc = mem.ptr(widget + 0x2C) if widget else None
        return "label", _count(mem.s32(desc + 8), mem.s32(desc + 4)) if desc else ""
    if kind == _QUANTITY:
        value = mem.s32(node + 0x30)
        return "panel", "" if value is None else f"{value:02d}"
    if kind == _ITEM_BOX_NAME:
        box = mem.ptr(node + 0x30)
        return "label", _str(mem, box + 8, 32) if box else ""
    if kind == _PAGE:
        panel = mem.ptr(node + 0x2C)
        page = mem.s32(panel + 0xCD0) if panel else None
        if page is None or not 0 <= page < 8:
            return "label", ""
        return "label", (txt.get(5, 2) or "").replace("#01", str(page + 1)).strip()
    return "label", ""


def _mon_panel(mem: N64Memory, txt: RomText, addr: Optional[int]) -> str:
    """Bottom panel of the Pokémon screen: species, HP, stats, moves."""
    mon = _mon(mem, addr)
    if mon is None:
        return ""
    stats = [f"{_lab(txt, 2, 0x12)} {mon.max_hp}"]
    stats += [f"{_lab(txt, 2, 0x13 + i)} {v}" for i, v in enumerate(mon.stats)]
    parts = [party.species_name(txt, mon.species), ", ".join(stats), mon_moves(txt, mon)]
    return ". ".join(p for p in parts if p)


# -- summary (fragment 27) ------------------------------------------------------

def _move_line(mem: N64Memory, txt: RomText, addr: int, slot: int, move: int) -> str:
    raw = mem.u8(addr + 0x20 + slot) or 0
    base = mem.u8(_MOVE_TABLE + (move - 1) * 6 + 5)
    pp = str(raw & 0x3F)
    if base is not None:
        pp = f"{pp}/{base + min(base // 5, 7) * (raw >> 6)}"
    return t("move_type_pp", move=party.move_name(txt, move),
             type=party.move_type(txt, move), pp=pp)


def _move_detail(mem: N64Memory, txt: RomText, addr: int, slot: int, move: int) -> str:
    entry = mem.read(_MOVE_TABLE + (move - 1) * 6, 6)
    parts = [_move_line(mem, txt, addr, slot, move)]
    if entry:
        power = entry[2] * 2 if move in (0x78, 0x99) else entry[2]
        accuracy = ((entry[4] * 100 // 255 + 2) // 5) * 5
        parts.append(f"{_lab(txt, 6, 0x13)} {power if entry[2] >= 2 else '---'}")
        parts.append(f"{_lab(txt, 6, 0x14)} {accuracy}%")
    description = " ".join((txt.get(0x0B, move - 1) or "").split())
    return ". ".join(p for p in parts + [description] if p)


def _summary(mem: N64Memory, txt: RomText, node: int, chain: tuple) -> list[_El]:
    """Summary window: unk_func_88205880_0098_008."""
    addr = mem.ptr(node + 0x78)
    mon = _mon(mem, addr)
    state = mem.s32(node + 0x80)
    if mon is None or state is None:
        return []

    def el(kind, key, text, sig=None):
        return _El(kind, ("summary", key), [text] if text else [], chain, 0, 1, sig)

    def cursor(off):
        grid = mem.ptr(node + off)
        cur = mem.s32(grid + 0x24) if grid else None
        return cur if cur is not None and 0 <= cur < 4 else None

    ident, exp = mem.u16(addr + 0x0E), mem.u32(addr + 0x10)
    owner = _clean((mem.read(addr + 0x3B, 11) or b"").split(b"\0")[0])
    types = party.mon_types(txt, mon)
    stats = [f"{_lab(txt, 6, 8)} {mon.hp}/{mon.max_hp}"]
    stats += [f"{_lab(txt, 6, 9 + i)} {v}" for i, v in enumerate(mon.stats)]
    info = [f"{_lab(txt, 6, 0x0D)} {ident or 0:05d}", f"{_lab(txt, 6, 0x0E)} {owner}",
            f"{_lab(txt, 6, 0x0F)} {exp or 0}",
            f"{_lab(txt, 6, 0x11)} {party.status_name(txt, mon.status, mon.hp == 0)}"]
    moves = [(i, m) for i, m in enumerate(mon.moves) if m]
    out = [
        el("label", "name", f"{t('mon_level', name=party.mon_name(txt, mon), level=mon.level)}. "
           f"{_lab(txt, 6, 0x16)} {mon.species:03d} {party.species_name(txt, mon.species)}"),
        el("label", "types", f"{_lab(txt, 6, 7)} {', '.join(types)}" if types else ""),
        el("label", "stats", ", ".join(stats)),
        el("label", "info", ", ".join(info)),
        el("label", "moves", ". ".join(_move_line(mem, txt, addr, i, m) for i, m in moves)),
    ]
    move_cur = cursor(0x70)
    move = mon.moves[move_cur] if move_cur is not None else 0
    if state == 0:
        out.append(el("label", "hint", f"{_t(txt, 6, 0)}. {_t(txt, 6, 1)}"))
    elif state == 1:
        out.append(el("label", "hint", _t(txt, 6, 2)))
        if move:
            out.append(el("list", "cursor", _move_detail(mem, txt, addr, move_cur, move),
                          (state, move_cur)))
    elif state in (2, 3):
        out.append(el("label", "hint", _t(txt, 6, 3)))
        first = mem.s32(node + 0x84)
        if state == 3 and first is not None and 0 <= first < 4 and mon.moves[first]:
            out.append(el("label", "picked",
                          t("lab_pc_marked", text=party.move_name(txt, mon.moves[first]))))
        if move:
            out.append(el("list", "cursor", party.move_name(txt, move), (state, move_cur)))
    elif state == 4:
        out.append(el("label", "hint", _t(txt, 6, 4)))
        answer = cursor(0x6C)
        if answer in (0, 1):
            out.append(el("list", "cursor", _t(txt, 6, 5 + answer), (state, answer)))
    return [e for e in out if e.texts]


# -- tree walk ------------------------------------------------------------------

def _walk(mem: N64Memory, txt: RomText, root: int) -> _Tree:
    known = list(_SCREENS) + [_SUMMARY_INPUT, _WINDOW, _SWITCHER, _FADE, _LABEL,
                              _TYPEWRITER, _TITLE, *_LISTS, _INSERT_LIST, _BOX_HEADER,
                              _PANE_HEADER, _MON_PANEL, _COUNT, _ITEM_HEADER, _QUANTITY,
                              _ITEM_BOX_NAME, _PAGE, *_ITEM_READERS]
    fns = {}                  # where each function is loaded now -> its link address
    for link in known:
        now = mem.frag(link)
        if now is not None:
            fns[now] = link
    tree = _Tree()
    seen: set[int] = set()
    slots: dict[int, int] = {}

    def visit(node: int, x: int, chain: tuple, slot: Optional[int], depth: int) -> None:
        if node in seen or len(seen) >= _MAX_NODES or depth > 48:
            return
        seen.add(node)
        head = mem.read(node, 0x2C)
        if head is None:
            return

        def word(off: int) -> int:
            return int.from_bytes(head[off:off + 4], "big")

        flags = int.from_bytes(head[_FLAGS:_FLAGS + 2], "big")
        if not flags & 1:
            return
        state = int.from_bytes(head[_STATE:_STATE + 2], "big")
        x += int.from_bytes(head[_X:_X + 2], "big", signed=True)
        draw, handler = fns.get(word(_DRAW)), fns.get(word(_INPUT))
        if handler in _SCREENS and tree.screen is None:
            tree.screen = _SCREENS[handler]
        key: object = node

        if handler == _SUMMARY_INPUT:
            window = mem.ptr(node + 0x2C)
            if window and (mem.u16(window + _FLAGS) or 0) & 1 and (mem.s32(window + 0x30) or 0) & 2:
                tree.windows.append(window)
                tree.els += _summary(mem, txt, node, chain + (window,))
            return
        only = None
        if draw == _WINDOW:
            if not (mem.s32(node + 0x30) or 0) & 2:
                return
            chain += (node,)
            tree.windows.append(node)
        elif draw == _SWITCHER:
            only = mem.s32(node + 0x2C)
            if (mem.s32(node + 0x30) or 0) <= 0 or only is None or not 0 <= only < 64:
                return
            if slot is None:
                slot = node
        elif draw == _FADE:
            if (mem.s32(node + 0x2C) or 0) >= 3:
                return
        elif draw in _LISTS or draw == _INSERT_LIST or (
                draw is None and fns.get(mem.u32(node + 0x40) or 0) in _ITEM_READERS):
            el = _list_el(mem, txt, fns, node, word(_DRAW), state, chain, x)
            if el:
                tree.els.append(el)
            return
        elif draw is not None:
            kind, text = _widget_text(mem, txt, draw, node)
            if text:
                if slot is not None:      # whatever a switcher shows is one place
                    order = slots[slot] = slots.get(slot, -1) + 1
                    key = (slot, order)
                tree.els.append(_El(kind, key, [text], chain, x))

        child = word(_CHILD)
        index = 0
        while mem.is_ptr(child) and index < 256:
            if only is None or index == only:
                visit(child, x, chain, slot, depth + 1)
            if index == only:
                break
            nxt = mem.ptr(child + _NEXT)
            if nxt is None:
                break
            child, index = nxt, index + 1

    visit(root, 0, (), None, 0)
    return tree


# -- what to say ----------------------------------------------------------------

class _Session:
    """What has been said on the screen whose root is `root`."""

    def __init__(self, root: int, screen: str) -> None:
        self.root, self.screen = root, screen
        self.since = time.monotonic()
        self.base: set[int] = set()       # windows that are the screen itself
        self.stack: list[int] = []        # popups, oldest first
        self.said: dict[object, dict] = {}
        self.active: Optional[int] = -1
        self.out = ""


_session: Optional[_Session] = None
_memo: tuple[float, int, Optional[str], str] = (0.0, 0, None, "")


def _focused(els: list[_El]) -> Optional[_El]:
    lists = [e for e in els if e.kind == "list"]
    return next((e for e in reversed(lists) if e.state & 1), lists[-1] if lists else None)


def _speech(tree: _Tree, s: _Session) -> str:
    open_now = set(tree.windows)
    settling = time.monotonic() - s.since < _BASE_SECONDS and not s.stack
    s.stack = [w for w in s.stack if w in open_now]
    for window in tree.windows:
        if window not in s.base and window not in s.stack:
            (s.base.add if settling else s.stack.append)(window)
    s.base &= open_now

    popups = [w for w in s.stack if any(w in e.chain for e in tree.els)]
    active = popups[-1] if popups else None
    if active is None:
        els = [e for e in tree.els if not any(w in s.stack for w in e.chain)]
    else:
        els = [e for e in tree.els if active in e.chain]

    focus = _focused(els)
    under = None                          # cursor of the screen below a message
    if focus is None and active is not None:
        under = _focused([e for e in tree.els if not any(w in s.stack for w in e.chain)])
    headers = [e for e in els if e.kind == "header"]
    pane = None
    if focus is not None and len(headers) > 1:
        pane = min(headers, key=lambda e: abs(e.x - focus.x))

    changed = active != s.active
    if changed and s.active is not None:
        s.said.pop(s.active, None)        # a popup that closed starts afresh
    first_time = active not in s.said
    said = s.said.setdefault(active, {})
    s.active = active

    def new(key: object, text: str, sig: object = None, quiet: bool = False,
            force: bool = False) -> bool:
        fresh = said.get(key) != (text, sig)
        said[key] = (text, sig)
        return (fresh or force) and not quiet

    item, labels, panels = [], [], []
    if focus is not None:
        for n, text in enumerate(focus.texts):
            if new(("item", n), text, focus.sig, force=changed and n == 0):
                item.append(text)
    if pane is not None and new("pane", pane.texts[0], quiet=first_time):
        labels.append(pane.texts[0])
    for e in els:
        if e.kind != "list" and new(e.key, e.texts[0]):
            (panels if e.kind == "panel" else labels).append(e.texts[0])

    if under is not None:
        below = s.said.setdefault(None, {})
        for n, text in enumerate(under.texts):
            if below.get(("item", n)) != (text, under.sig):
                below[("item", n)] = (text, under.sig)
                item.append(text)

    parts = labels + item + panels if changed or first_time else item + labels + panels
    if parts:
        s.out = " ".join(p if p[-1] in ".?!:" else p + "." for p in parts).rstrip(".")
    return s.out


def _scan(mem: N64Memory, txt: RomText) -> tuple[Optional[str], str]:
    global _session, _memo
    now = time.monotonic()
    if now - _memo[0] < _MEMO_SECONDS and _memo[1] == id(mem):
        return _memo[2], _memo[3]
    screen, text = None, ""
    if mem.frag_loaded(_FRAG_WIDGETS) and (mem.frag_loaded(_FRAG_PC) or mem.frag_loaded(_FRAG_LIST)):
        root = lab._root(mem)
        tree = _walk(mem, txt, root) if root else _Tree()
        screen = tree.screen
        if screen is not None:
            if _session is None or (_session.root, _session.screen) != (root, screen):
                _session = _Session(root, screen)
            text = _speech(tree, _session)
    if screen is None:
        _session = None
    _memo = (now, id(mem), screen, text)
    return screen, text


def _reader(name: str) -> Callable[[N64Memory, RomText], Optional[str]]:
    def read(mem: N64Memory, txt: RomText) -> Optional[str]:
        screen, text = _scan(mem, txt)
        return text if screen == name else None
    read.__name__ = f"pc_{name}"
    return read


pc_boxes = _reader("boxes")
pc_pokemon = _reader("pokemon")
pc_items = _reader("items")
pc_list = _reader("list")

# Before lab.pc_menu: these return None on the PC main menu.
READERS = (
    ("lab_pc_list", pc_list),
    ("lab_pc_boxes", pc_boxes),
    ("lab_pc_items", pc_items),
    ("lab_pc_pokemon", pc_pokemon),
)
