"""
Readers for the Lab's trade machine and the Gallery sub-screens.

Same contract as menus.py: return what is highlighted or shown, "" when
the screen is loaded but there is nothing to say, None when it is not
the screen on display.

Layouts from pret/pokestadium: src/fragments/41 (trade), 42 (sticker
sheet), 43 (shared Gallery data and dialog box), 44 (album), 45 (film),
46 (enlarge), 47 (Pokémon picker), 15 (camera) and src/30640.h.

The Gallery loads its sub-screens one after another at the same RAM
address, so gFragments keeps stale entries that still point at a valid
"FRAGMENT" header. Each reader therefore also checks the sizes stored
in the header (they differ for every fragment).
"""

import re
from typing import Callable, Optional

import party
from n64 import N64Memory
from text import RomText, decode
from userdata import items, t

Reader = Callable[[N64Memory, RomText], Optional[str]]

# Fragment base -> header words at +0x14 (relocOffset, sizeInRom, sizeInRam).
_SIGNATURES = {
    0x82F00000: "0001442000015e8000021270",   # 41 trade
    0x83300000: "000032e000003e0000003450",   # 42 sticker sheet
    0x83500000: "00003fc0000049a0000040e0",   # 44 album
    0x83600000: "000032f000003ae0000033d0",   # 45 film
    0x83700000: "000004c000000680000004d0",   # 46 enlarge
    0x83800000: "000056500000668000023880",   # 47 Pokémon picker
    0x86900000: "0000a6100000bf900000b630",   # 15 camera
}

_PLACEHOLDER = re.compile(r"#(\d\d)")

F_TRADE = 0x21
F_GALLERY = 0x2C
F_ENTRY = 0x1A
F_CAMERA = 0x2B
F_COMMON = 6          # HP, ID/, OT/, L, No.


# -- helpers --------------------------------------------------------------------

def _loaded(mem: N64Memory, base: int) -> bool:
    head = mem.read(base + 0x14, 12)
    return head is not None and head.hex() == _SIGNATURES[base]


def _g(txt: RomText, file_no: int, index: int, **fill) -> str:
    """A game string; #NN placeholders take fill["pNN"] or vanish."""
    raw = txt.get(file_no, index) or ""
    return _PLACEHOLDER.sub(lambda m: str(fill.get("p" + m.group(1), "")), raw).strip()


def _own(key: str, default: str, **values) -> str:
    """The mod's own words; `default` until the key is in messages.json."""
    text = t(key, **values)
    return default.format(**values) if text == key else text


def _join(*parts: str) -> str:
    out = ""
    for part in parts:
        part = (part or "").strip()
        if not part:
            continue
        if out:
            out += " " if out[-1] in ".?!:" else ". "
        out += part
    return out


def _string(mem: N64Memory, addr: int, max_len: int = 64) -> str:
    raw = mem.cstring(addr, max_len)
    return decode(raw) if raw else ""


def _mon_level(name: str, level: int) -> str:
    return t("mon_level", name=name, level=level)


def _slot(number: int, text: str) -> str:
    return t("slot_prefix", number=number) + (text or t("empty"))


def _c_down(text: str) -> str:
    buttons = items("move_buttons")
    return t("button_prefix", button=buttons[2], text=text) if len(buttons) > 2 else text


# A heading (title, question, help line) is said with the first focus
# text; once the cursor moves only the focus is said, until `key` changes.
_ctx_key: object = None
_ctx_first = ""
_ctx_moved = False
_ctx_used = False


def _headed(key: object, heading: str, focus: str) -> str:
    global _ctx_key, _ctx_first, _ctx_moved, _ctx_used
    _ctx_used = True
    if key != _ctx_key:
        _ctx_key, _ctx_first, _ctx_moved = key, focus, False
    elif focus != _ctx_first:
        _ctx_moved = True
    return focus if _ctx_moved and focus else _join(heading, focus)


def _screen(func: Reader) -> Reader:
    def reader(mem: N64Memory, txt: RomText) -> Optional[str]:
        global _ctx_key, _ctx_used
        _ctx_used = False
        text = func(mem, txt)
        if text is not None and not _ctx_used:
            _ctx_key = None
        return text
    reader.__name__ = func.__name__
    reader.__doc__ = func.__doc__
    return reader


# -- Trade machine (fragment 41) ---------------------------------------------------

_TR = 0x82F00000
_TR_STATE = 0x82F14428       # D_82F14428: 1 welcome, 2 paks, 4 list, 5/6 trade, 7 leaving
_TR_MESSAGE = 0x82F14438     # D_82F14438: typed message, char* at +0x10
_TR_PAKS = 0x82F14450        # D_82F14450[4] of 0x16: +6 ID, +8 name
_TR_LISTS = 0x82F144D0       # D_82F144D0[2] of 0x6298
_TR_LIST_SIZE = 0x6298
_TR_TABS = 0x0CA8            # 13 tabs of 0x69C: +0 count, +0xC Pokémon[20]
_TR_TAB_SIZE = 0x69C
_TR_SIDE = 0x82F20A04        # D_82F20A04: list on screen
_TR_SUMMARY = 0x82F20A10     # D_82F20A10: +0 state, +0x14 Pokémon
_TR_SUMMARY_CURSOR = 0x82F20A38
_TR_PAK_MENU = 0x82F20A40    # D_82F20A40: +0 state, +4 error
_TR_PAK_SLOTS = 0x82F20A88   # D_82F20A88[4] of 0x190: +2 controller, +4 status
_TR_PAK_CURSOR = 0x82F210D2
_TR_PAK_YESNO = 0x82F210D4
_TR_PAK_CHOSEN = 0x82F210D8  # s16[2] controllers
_TR_DEAL = 0x82F210E0        # D_82F210E0: +0 state, +4 flags, +8/+0xA progress, +0x10 error
_TR_DEAL_MONS = 0x82F21120   # two Pokémon pointers
_TR_DEAL_CURSOR = 0x82F21128
_TR_ARRIVAL = 0x82F21238     # D_82F21238: +2 state, +0x24 Pokémon, +0x30 message box
_MOVE_TABLE = 0x80072B00     # D_80072B00: 6 bytes per move, PP at +5
_TRADE_EVOLVED = (0x41, 0x44, 0x4C, 0x5E)   # what the four trade evolutions become


def _id_text(txt: RomText, number: Optional[int]) -> str:
    label = _g(txt, F_COMMON, 0x0D).rstrip("/")
    return f"{label} {number:05d}" if number is not None else label


def _tr_pak(mem: N64Memory, txt: RomText, controller: Optional[int]) -> str:
    if controller is None or not 0 <= controller < 4:
        return ""
    base = _TR_PAKS + controller * 0x16
    name = _string(mem, base + 8, 14)
    return f"{name}, {_id_text(txt, mem.u16(base + 6))}" if name else ""


def _tr_species_ok(species: Optional[int]) -> bool:
    return species is not None and 0 < species < 0x98


def _tr_summary(mem: N64Memory, txt: RomText, addr: int) -> str:
    raw = mem.read(addr, party.MON_SIZE)
    mon = party.read_mon(mem, addr)
    if raw is None or mon is None:
        return ""
    types = ", ".join(party.mon_types(txt, mon))
    labels = [_g(txt, F_TRADE, 0x0D + i) for i in range(4)]
    stats = ", ".join(f"{label} {value}" for label, value in zip(labels, mon.stats))
    moves = []
    for i, move in enumerate(mon.moves):
        if not move:
            break
        if move >= 0xA6:
            continue
        base = mem.u8(_MOVE_TABLE + (move - 1) * 6 + 5)
        pp = str(mon.pp[i])
        if base is not None:
            pp += f"/{base + (raw[0x20 + i] >> 6) * min(base // 5, 7)}"
        moves.append(t("move_type_pp", move=party.move_name(txt, move),
                       type=party.move_type(txt, move), pp=pp))
    return _join(
        _mon_level(mon.nickname, mon.level),
        f"{_g(txt, F_COMMON, 0x16)} {mon.species} {party.species_name(txt, mon.species)}",
        f"{_g(txt, F_TRADE, 0x0C)} {types}",
        f"{_g(txt, F_COMMON, 8)} {mon.hp}/{mon.max_hp}",
        stats,
        ". ".join(moves))


def _tr_deal_mon(mem: N64Memory, txt: RomText, addr: Optional[int]) -> str:
    raw = mem.read(addr, party.MON_SIZE) if addr else None
    if raw is None:
        return ""
    return _join(
        f"{_g(txt, F_COMMON, 0x16)} {raw[0]} {party.species_name(txt, raw[0])}",
        f"{_g(txt, F_TRADE, 0x14)} {decode(raw[0x30:0x3B])}",
        f"{_g(txt, F_TRADE, 0x15)} {decode(raw[0x3B:0x46])}",
        _id_text(txt, int.from_bytes(raw[0x0E:0x10], "big")))


def _tr_deal(mem: N64Memory, txt: RomText) -> Optional[str]:
    """The two Pokémon side by side: Trade? / what to do after it."""
    head = mem.read(_TR_DEAL, 0x12)
    if head is None:
        return None
    state, flags, done_a, done_b, error = (
        int.from_bytes(head[o:o + 2], "big", signed=True) for o in (0, 4, 8, 0xA, 0x10))
    if state == 0:
        return None
    if error != -1:
        # Save trouble; the Game Pak named is the one being written.
        side = done_a if done_a < 2 else done_b
        controller = mem.s16(_TR_LISTS + (side & 1) * _TR_LIST_SIZE + 0x0E) or 0
        first = {0: _g(txt, F_TRADE, 0x1F),
                 2: _g(txt, F_TRADE, 0x20, p01=controller + 1),
                 3: _g(txt, F_TRADE, 0x21)}.get(error, "")
        return _join(first, _g(txt, F_TRADE, 0x22) if error else "")
    if state == 8:
        return ""
    cursor = mem.s16(_TR_DEAL_CURSOR) or 0
    if flags & 1:
        done = _g(txt, F_TRADE, 0x1D)
        if state in (5, 6, 7):
            return _g(txt, F_TRADE, 0x1E)
        if state in (2, 4) and 0 <= cursor < 3:
            return _headed("trade_saved", done, _g(txt, F_TRADE, 0x1A + cursor))
        return done
    sides = []
    for i in range(2):
        text = _tr_deal_mon(mem, txt, mem.ptr(_TR_DEAL_MONS + i * 4))
        pak = _tr_pak(mem, txt, mem.s16(_TR_LISTS + i * _TR_LIST_SIZE + 0x0E)) if flags & 4 else ""
        sides.append(_join(pak, text))
    question = _join(*sides, _g(txt, F_TRADE, 0x16))
    return _headed("trade_deal", question, _g(txt, F_TRADE, 0x17 + (cursor & 1)))


def _tr_arrival(mem: N64Memory, txt: RomText) -> Optional[str]:
    """The traded Pokémon shown one at a time; only an evolution has text."""
    if not mem.s16(_TR_ARRIVAL + 2):
        return None
    mon = mem.ptr(_TR_ARRIVAL + 0x24)
    species = mem.u8(mon) if mon else None
    if species in _TRADE_EVOLVED and (mem.s16(_TR_ARRIVAL + 0x36) or 0) > 0:
        return _g(txt, F_TRADE, 0x19, p33=party.species_name(txt, species - 1),
                  p34=party.species_name(txt, species))
    return ""


def _tr_list(mem: N64Memory, txt: RomText) -> Optional[str]:
    side = mem.s16(_TR_SIDE)
    if side not in (0, 1):
        return None
    base = _TR_LISTS + side * _TR_LIST_SIZE
    head = mem.read(base, 0x22)
    if head is None or not int.from_bytes(head[0:2], "big"):
        return None
    controller, tab, col, row = (
        int.from_bytes(head[o:o + 2], "big", signed=True) for o in (0x0E, 0x10, 0x18, 0x1A))
    if not (0 <= tab < 13 and 0 <= col < 5 and 0 <= row < 4):
        return ""

    summary = mem.read(_TR_SUMMARY, 2)
    if summary and int.from_bytes(summary, "big"):
        mon = mem.ptr(_TR_SUMMARY + 0x14)
        if mon is None:
            return ""
        cursor = mem.s16(_TR_SUMMARY_CURSOR) or 0
        question = _join(_tr_summary(mem, txt, mon), _g(txt, F_TRADE, 0x11))
        return _headed(("trade_summary", mon), question, _g(txt, F_TRADE, 0x12 + (cursor & 1)))

    tab_base = base + _TR_TABS + tab * _TR_TAB_SIZE
    count = mem.s16(tab_base) or 0
    index = row * 5 + col
    focus = t("empty")
    if index < count:
        raw = mem.read(tab_base + 0x0C + index * party.MON_SIZE, party.MON_SIZE)
        if raw:
            name = decode(raw[0x30:0x3B])
            focus = _mon_level(name, raw[0x24]) if _tr_species_ok(raw[0]) else name
    title = _g(txt, F_TRADE, 0x0B, p01=tab) if tab else _g(txt, F_TRADE, 0x0A)
    return _headed(("trade_list", side, tab), _join(_tr_pak(mem, txt, controller), title), focus)


def _tr_paks(mem: N64Memory, txt: RomText) -> Optional[str]:
    head = mem.read(_TR_PAK_MENU, 6)
    state = int.from_bytes(head[0:2], "big", signed=True) if head else 0
    if not state:
        return None
    if state == 11:
        return ""
    chosen = [mem.s16(_TR_PAK_CHOSEN + i * 2) for i in range(2)]
    title = _g(txt, F_TRADE, 1)
    if state in (3, 4, 5):
        error = int.from_bytes(head[4:6], "big", signed=True)
        return _g(txt, F_TRADE, 5 + error) if 1 <= error <= 4 else ""
    if state in (7, 8, 9):
        cursor = mem.s16(_TR_PAK_YESNO) or 0
        question = _join(title, *(_tr_pak(mem, txt, c) for c in chosen), _g(txt, F_TRADE, 3))
        return _headed("trade_paks_ok", question, _g(txt, F_TRADE, 4 + (cursor & 1)))
    heading = _join(title, _tr_pak(mem, txt, chosen[0]), _g(txt, F_TRADE, 2))
    cursor = mem.s16(_TR_PAK_CURSOR)
    if cursor is None or not 0 <= cursor < 3:
        return heading
    slot = mem.read(_TR_PAK_SLOTS + (cursor + 1) * 0x190, 6)
    if slot is None:
        return heading
    controller, status = (int.from_bytes(slot[o:o + 2], "big", signed=True) for o in (2, 4))
    focus = _tr_pak(mem, txt, controller) if status in (0, 3, 4) else ""
    return _headed("trade_paks", heading, focus or _own("unknown_pak", "Unknown Game Pak"))


@_screen
def trade(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Lab > Trade: Game Pak choice, both lists, summary, the trade itself."""
    if not _loaded(mem, _TR):
        return None
    state = mem.s32(_TR_STATE)
    if state is None or state == 7:
        return None
    for part in (_tr_deal, _tr_arrival, _tr_list, _tr_paks):
        text = part(mem, txt)
        if text is not None:
            return text
    message = mem.ptr(_TR_MESSAGE + 0x10)
    return _string(mem, message, 256) if message else ""


# -- Gallery: shared data (fragment 43) --------------------------------------------

_GA_LAYOUT = 0x83407AE4      # D_83407AE4: 0 = 4 photos x4, 1 = 16 photos
_GA_BONUS = 0x83407AE8       # D_83407AE8: bonus stickers
_GA_FILM = 0x83402EE0        # D_83402EE0[24] photos of 0x8C
_GA_KEEP = 0x83403C00        # D_83403C00[24] s32 marks on the film screen
_GA_SHEET_16 = 0x83407B38    # D_83407B38: grid of the 16-photo sheet
_GA_DIALOG_STATE = 0x83402E40
_GA_DIALOG_KIND = 0x83407C00
_GA_DIALOG_CURSOR = 0x83407C0A
_PHOTO_SIZE = 0x8C


def _photo_name(mem: N64Memory, txt: RomText, photo: Optional[int]) -> str:
    """Whose photo it is ("" for an empty frame): +4 model, +0x72
    species, +0x73 nickname (func_800318C4, func_8003107C)."""
    raw = mem.read(photo, _PHOTO_SIZE) if photo else None
    if raw is None or not (0 < raw[4] < 0x98 or raw[4] == 0x99):
        return ""
    species = 0x19 if raw[0x72] == 0x99 else raw[0x72]
    return decode(raw[0x73:0x7E]) or party.species_name(txt, species)


def _grid(mem: N64Memory, grid: int) -> Optional[tuple[int, int, int, int, int]]:
    """(cursor, held, page, pages, per page) of an unk_D_83407B38."""
    raw = mem.read(grid, 0x20)
    if raw is None:
        return None
    cursor, held, page, pages, _, per_page = (
        int.from_bytes(raw[o:o + 4], "big", signed=True) for o in range(0, 0x18, 4))
    return cursor, held, page, pages, per_page


def _grid_photo(mem: N64Memory, grid: int, index: int) -> Optional[int]:
    if not 0 <= index < 36:
        return None
    slot = mem.ptr(grid + 0x20 + index * 4)
    return mem.ptr(slot + 0x18) if slot else None


def _dialog(mem: N64Memory, txt: RomText) -> Optional[str]:
    """The Gallery's pop-up box (func_834028D0)."""
    if mem.s16(_GA_DIALOG_STATE) not in (1, 2):
        return None
    kind = mem.s16(_GA_DIALOG_KIND)
    cursor = mem.s16(_GA_DIALOG_CURSOR) or 0
    if kind in (0, 1):
        return _g(txt, F_ENTRY, 0x29 + kind)
    if kind == 2 and 0 <= cursor < 3:
        option = _join(_g(txt, F_GALLERY, 0x2B + cursor),
                       _g(txt, F_GALLERY, 0x36) if cursor == 1 else "")
        return _headed("gallery_dialog_2", _g(txt, F_GALLERY, 0x2A), option)
    if kind == 3 and 0 <= cursor < 3:
        return _headed("gallery_dialog_3", _g(txt, F_GALLERY, 0x2E),
                       _g(txt, F_GALLERY, 0x2F + cursor))
    if kind == 4:
        return _g(txt, F_GALLERY, 0x41)
    return ""


# -- Gallery: sticker sheet (fragment 42) ------------------------------------------

_SH = 0x83300000
_SH_MODE = 0x833032E0        # D_833032E0: 0 menu, 1 placing a photo, 2 moving photos
_SH_STATE = 0x833032E4       # D_833032E4
_SH_GRID_4 = 0x833032E8      # D_833032E8: grid of the 4-photo sheet
_SH_REFUSED = 0x833033A0     # D_833033A0: the option was refused
_SH_PRINT_STEP = 0x83303434  # D_83303434
_SH_MENU = 0x833031B4        # D_833031B4[7] of 0x18: +8 title, +0xC reasons, +0x12 disabled
_SH_CURSOR = 0x83402E28      # D_83402E28


@_screen
def gallery_sheet(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Gallery main screen, except the plain menu (menus_extra.gallery):
    refusals, the print question, and placing / moving photos."""
    if not _loaded(mem, _SH):
        return None
    mode, state = mem.s32(_SH_MODE), mem.s32(_SH_STATE)
    if mode is None or state is None:
        return None
    if state in (0, 8):
        return None if mode == 0 else ""
    box = _dialog(mem, txt)
    if box is not None:
        return box

    if mode == 0:
        if state == 5:
            if mem.s32(_SH_PRINT_STEP):
                return _g(txt, F_GALLERY, 0x1D)
            return _g(txt, F_GALLERY, 0x45 if mem.s32(_GA_BONUS) else 0x1B)
        cursor = mem.s32(_SH_CURSOR)
        if mem.s32(_SH_REFUSED) and cursor is not None and 0 <= cursor < 7:
            item = _SH_MENU + cursor * 0x18
            reasons = mem.ptr(item + 0x0C)
            disabled = mem.s16(item + 0x12) or 0
            reason = mem.s16(reasons + (disabled - 1) * 2) if reasons and disabled > 0 else None
            if reason is not None and reason >= 0:
                return _join(_g(txt, F_GALLERY, mem.s16(item + 8) or 0),
                             _g(txt, F_GALLERY, reason))
        return None

    grid = _GA_SHEET_16 if mem.s32(_GA_LAYOUT) else _SH_GRID_4
    info = _grid(mem, grid)
    if info is None:
        return ""
    cursor, held, page, _, per_page = info
    index = page * per_page + cursor
    focus = _slot(index + 1, _photo_name(mem, txt, _grid_photo(mem, grid, index)))
    if mode == 1:
        heading = _join(_g(txt, F_GALLERY, 7), _g(txt, F_GALLERY, 0x17 if state == 4 else 0x16))
        return _headed(("sheet", 1, state == 4), heading, focus)
    heading = _join(_g(txt, F_GALLERY, 8),
                    _g(txt, F_GALLERY, 0x19 if held == -1 else 0x1A),
                    _c_down(_g(txt, F_GALLERY, 0x3C)) if held == -1 else "")
    return _headed(("sheet", 2, held), heading, focus)


# -- Gallery: album (fragment 44) ----------------------------------------------------

_AL = 0x83500000
_AL_STATE = 0x83503FC0       # D_83503FC0
_AL_GRID = 0x83503FC8        # D_83503FC8: 36 photos, 6 a page
_AL_MODE = 0x8350407C        # D_8350407C: 0 from Gallery, 1 from Film, 2 picking a photo
_AL_ON_SHEET = 0x83504090    # D_83504090[36] u16: 1 on the 4 sheet, 2 on the 16 sheet


@_screen
def gallery_album(mem: N64Memory, txt: RomText) -> Optional[str]:
    if not _loaded(mem, _AL):
        return None
    state, mode = mem.s32(_AL_STATE), mem.s32(_AL_MODE)
    info = _grid(mem, _AL_GRID)
    if state is None or mode is None or info is None or state == 4:
        return ""
    cursor, held, page, pages, per_page = info
    row = cursor // 3
    if mode == 2:
        help_id = 0x29
    elif row < 2:
        help_id = 0x25
    elif held != -1:
        help_id = 0x26
    else:
        help_id = 0x28 if mode == 1 else 0x27
    heading = _join(
        _g(txt, F_GALLERY, 3 if mode == 2 else 1),
        f"{_g(txt, F_GALLERY, 0x3A)} {page + 1}/{pages}",
        _g(txt, F_GALLERY, help_id),
        _c_down(_g(txt, F_GALLERY, 0x3C)) if held == -1 else "")
    if row < 2:
        index = page * per_page + cursor
        focus = _slot(index + 1, _photo_name(mem, txt, _grid_photo(mem, _AL_GRID, index)))
        marks = mem.u16(_AL_ON_SHEET + index * 2) or 0
        for bit, count in ((2, 16), (1, 4)):
            if marks & bit:
                focus += ", " + _own("gallery_sheet_mark", "sheet of {count}", count=count)
    elif held != -1:
        focus = _g(txt, F_GALLERY, 0x3B)
    else:
        focus = _g(txt, F_GALLERY, 0x38 if mode == 1 else 0x37)
    return _headed(("album", mode, page, help_id, held != -1), heading, focus)


# -- Gallery: film (fragment 45) -----------------------------------------------------

_FI = 0x83600000
_FI_STATE = 0x836032F0       # D_836032F0: 2 = "unmarked photos will be deleted"
_FI_NOTICE = 0x836032F4      # D_836032F4: 1 album full, 2 delete question
_FI_GRID = 0x83603300        # D_83603300: 24 photos, 6 a page
_FI_MARKED = 0x836033B4      # D_836033B4
_FI_ROOM = 0x836033B8        # D_836033B8: free frames in the album


@_screen
def gallery_film(mem: N64Memory, txt: RomText) -> Optional[str]:
    if not _loaded(mem, _FI):
        return None
    state, notice = mem.s32(_FI_STATE), mem.s32(_FI_NOTICE) or 0
    info = _grid(mem, _FI_GRID)
    if state is None or info is None or state == 3:
        return ""
    if state == 2:
        return _g(txt, F_GALLERY, 0x24)
    cursor, _, page, _, per_page = info
    row, col = cursor // 3, cursor % 3
    if notice in (1, 2):
        help_id = (0x21, 0x24)[notice - 1]
    elif row < 2:
        help_id = 0x1E
    else:
        help_id = 0x22 if col == 0 else 0x23
    left = (mem.s32(_FI_ROOM) or 0) - (mem.s32(_FI_MARKED) or 0)
    heading = _join(_g(txt, F_GALLERY, 2), _g(txt, F_GALLERY, help_id),
                    _g(txt, F_GALLERY, 0x20, p02=left),
                    _c_down(_g(txt, F_GALLERY, 0x3C)))
    if row < 2:
        index = page * per_page + cursor
        focus = _slot(index + 1, _photo_name(mem, txt, _GA_FILM + index * _PHOTO_SIZE)
                      if 0 <= index < 24 else "")
        if 0 <= index < 24 and mem.s32(_GA_KEEP + index * 4):
            focus += ", " + _own("gallery_marked", "marked")
    else:
        focus = _g(txt, F_GALLERY, 0x39 if col == 0 else 0x37)
    return _headed(("film", help_id), heading, focus)


# -- Gallery: enlarged photo (fragment 46) -------------------------------------------

_EN = 0x83700000
_EN_SLOT = 0x837004B0        # D_837004B0
_EN_STATE = 0x837004C0       # D_837004C0


@_screen
def gallery_enlarge(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Only the picture is on screen; say whose it is."""
    if not _loaded(mem, _EN):
        return None
    if mem.s32(_EN_STATE) == 2:
        return ""
    slot = mem.ptr(_EN_SLOT)
    name = _photo_name(mem, txt, mem.ptr(slot + 0x18) if slot else None)
    return _join(_g(txt, F_GALLERY, 0x3C), name)


# -- Gallery: choosing the Pokémon to photograph (fragment 47) ------------------------

_PK = 0x83800000
_PK_STATE = 0x83805654       # D_83805654
_PK_SOURCES = 0x8380548C     # D_8380548C[6] of 0xE: +0 shown, +1 problem
_PK_PAKS = 0x83806778        # D_83806778[4] of 0x14: +4 ID, +6 name
_PK_SOURCE_STATE = 0x838067D8
_PK_SOURCE_CURSOR = 0x838067E0
_PK_LIST = 0x838067F0        # D_838067F0: +0 state, +0x1C tab, +0x24 column, +0x28 row, +0x160 first row
_PK_ENTRY = 0xCD8            # list cell; Pokémon struct at +4
_PK_ROW_NEXT = 0x2688


def _pk_list(mem: N64Memory, txt: RomText) -> Optional[str]:
    raw = mem.read(_PK_LIST, 0x2C)
    if raw is None or not int.from_bytes(raw[0:4], "big"):
        return None
    tab, col, steps = (int.from_bytes(raw[o:o + 4], "big", signed=True) for o in (0x1C, 0x24, 0x28))
    row = mem.ptr(_PK_LIST + 0x160)
    if not (0 <= col < 3 and 0 <= steps < 6):
        return ""
    for _ in range(steps):
        row = mem.ptr(row + _PK_ROW_NEXT) if row else None
    mon = mem.read(row + col * _PK_ENTRY + 4, party.MON_SIZE) if row else None
    focus = _mon_level(decode(mon[0x30:0x3B]), mon[0x24]) if mon and mon[0] else t("empty")
    if tab == 0:
        where = _g(txt, F_GALLERY, 0x42)
    elif tab == 13:
        where = _g(txt, F_ENTRY, 0x13)
    else:
        where = _g(txt, F_GALLERY, 0x43, p02=tab)
    return _headed(("picker_list", tab), _join(_g(txt, F_GALLERY, 4), where), focus)


@_screen
def gallery_picker(mem: N64Memory, txt: RomText) -> Optional[str]:
    if not _loaded(mem, _PK):
        return None
    if mem.s32(_PK_STATE) == 4:
        return ""
    box = _dialog(mem, txt)
    if box is not None:
        return box
    text = _pk_list(mem, txt)
    if text is not None:
        return text
    cursor = mem.s32(_PK_SOURCE_CURSOR)
    if mem.s32(_PK_SOURCE_STATE) not in (3, 6) or cursor is None or not 0 <= cursor < 6:
        return ""
    if cursor == 5:
        return _headed("picker_source", _g(txt, F_GALLERY, 4), _g(txt, F_GALLERY, 0x34))
    heading = _join(_g(txt, F_GALLERY, 4), _g(txt, F_GALLERY, 0x35))
    if cursor == 4:
        return _headed("picker_source", heading, _g(txt, F_GALLERY, 0x33))
    pak = _PK_PAKS + cursor * 0x14
    name = _string(mem, pak + 6, 14)
    if mem.u8(_PK_SOURCES + cursor * 0xE + 1) or not name:
        described = _own("unknown_pak", "Unknown Game Pak")
    else:
        described = f"{name}, {_id_text(txt, mem.u16(pak + 4))}"
    return _headed("picker_source", heading,
                   _join(t("controller", number=cursor + 1), described))


# -- Gallery: camera (fragment 15) ---------------------------------------------------

_CA = 0x86900000
_CA_RESULT = 0x8690A67C      # D_8690A67C: non-zero once leaving
_CA_MON = 0x8690A6A0         # D_8690A6A0: the Pokémon, nickname at +0x30
_CA_VIEW = 0x8690A710        # D_8690A710 -> +0x14 name plate style (0 = hidden)
_CA_SHOTS = 0x8690B344       # D_8690B344: photos taken
_CA_PHASE = 0x8690B348       # D_8690B348: 4 = "Out of film!"
_CA_BG_OPEN = 0x8690B380     # D_8690B380
_CA_BG_TOP = 0x8690B384      # D_8690B384
_CA_BG_ROW = 0x8690B388      # D_8690B388
_CA_BG_NAMES = 0x86908C58    # D_86908C58[16] char*
_CA_HELP_STATE = 0x8690B3C0  # D_8690B3C0.unk_00: 0xFF = no help box
_CA_HELP_TEXT = 0x8690B4D0   # D_8690B4D0: the whole help sentence


@_screen
def gallery_camera(mem: N64Memory, txt: RomText) -> Optional[str]:
    """Snap mode and How to snap: film left, name plate, background
    list, the tutorial sentences."""
    if not _loaded(mem, _CA):
        return None
    shots = mem.s32(_CA_SHOTS)
    if shots is None or mem.s32(_CA_RESULT):
        return ""
    if mem.s32(_CA_BG_OPEN):
        index = (mem.s32(_CA_BG_TOP) or 0) + (mem.s32(_CA_BG_ROW) or 0)
        name = mem.ptr(_CA_BG_NAMES + index * 4) if 0 <= index < 16 else None
        return _string(mem, name) if name else ""
    phase = mem.s32(_CA_PHASE)
    if phase == 4:
        return _g(txt, F_CAMERA, 0)
    if phase:
        return ""
    if mem.s32(_CA_HELP_STATE) != 0xFF:
        return _string(mem, _CA_HELP_TEXT, 255)
    view = mem.ptr(_CA_VIEW)
    name = _string(mem, _CA_MON + 0x30, 11) if view and mem.u8(view + 0x14) else ""
    return _join(name, f"{_g(txt, F_GALLERY, 2)} {24 - shots}")


# Deepest first. All of these go before lab.hub and menus_extra.gallery.
READERS: tuple[tuple[str, Reader], ...] = (
    ("trade", trade),
    ("gallery_enlarge", gallery_enlarge),
    ("gallery_camera", gallery_camera),
    ("gallery_picker", gallery_picker),
    ("gallery_film", gallery_film),
    ("gallery_album", gallery_album),
    ("gallery_sheet", gallery_sheet),
)
