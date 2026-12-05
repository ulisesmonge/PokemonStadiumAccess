"""
Pokémon and team structures shared by menus and battle.

Layouts come from the pret/pokestadium decompilation (src/29BA0.h).
"""

from dataclasses import dataclass
from typing import Optional

from n64 import N64Memory
from text import FILE_MOVES, FILE_SPECIES, FILE_STATUSES, FILE_TYPES, RomText, decode
from userdata import t

GAME_DATA = 0x800AE540        # mode, teams, rosters (size 0x11F8)
TEAMS = GAME_DATA + 0x004     # 4 teams of TEAM_SIZE bytes
TEAM_SIZE = 0x21C
TEAM_COUNT_OFF = 0x002
TEAM_NAME_OFF = 0x008
TEAM_MONS_OFF = 0x01C
MON_SIZE = 0x54

# Gen-1 status byte -> index into the game's status-name table.
_STATUS_BITS = ((0x40, 6), (0x20, 5), (0x10, 4), (0x08, 3))


@dataclass
class Mon:
    species: int
    hp: int
    max_hp: int
    level: int
    status: int
    moves: tuple[int, ...]
    pp: tuple[int, ...]
    nickname: str
    types: tuple[int, int] = (0, 0)
    stats: tuple[int, ...] = ()     # Attack, Defense, Speed, Special

    @property
    def valid(self) -> bool:
        return 1 <= self.species <= 151 and 0 < self.max_hp < 1000 and self.hp <= self.max_hp


def read_mon(mem: N64Memory, addr: int) -> Optional[Mon]:
    d = mem.read(addr, MON_SIZE)
    if d is None:
        return None
    return Mon(
        species=d[0x00],
        hp=int.from_bytes(d[0x02:0x04], "big"),
        max_hp=int.from_bytes(d[0x26:0x28], "big"),
        level=d[0x24],
        status=d[0x05],
        moves=tuple(d[0x09:0x0D]),
        pp=tuple(b & 0x3F for b in d[0x20:0x24]),
        nickname=decode(d[0x30:0x3B]),
        types=(d[0x06], d[0x07]),
        stats=tuple(int.from_bytes(d[o:o + 2], "big") for o in (0x28, 0x2A, 0x2C, 0x2E)),
    )


def read_team(mem: N64Memory, team_addr: int) -> list[Mon]:
    """Valid Pokémon of the team struct at team_addr, in slot order."""
    count = mem.u8(team_addr + TEAM_COUNT_OFF) or 0
    mons = []
    for i in range(min(count, 6)):
        mon = read_mon(mem, team_addr + TEAM_MONS_OFF + i * MON_SIZE)
        if mon and mon.valid:
            mons.append(mon)
    return mons


def species_name(txt: RomText, species: int) -> str:
    return txt.get(FILE_SPECIES, species - 1) or t("unknown_pokemon", number=species)


def mon_name(txt: RomText, mon: Mon) -> str:
    return mon.nickname or species_name(txt, mon.species)


def label(txt: RomText, nickname: str, species: int) -> str:
    """Nickname plus the species when they differ. The game shows the
    species as a picture or model next to the nickname, never as text."""
    kind = species_name(txt, species)
    if not nickname or nickname.strip().upper() == kind.strip().upper():
        return nickname or kind
    return t("nickname_species", nickname=nickname, species=kind)


def mon_label(txt: RomText, mon: Mon) -> str:
    return label(txt, mon.nickname, mon.species)


def move_name(txt: RomText, move: int) -> str:
    return txt.get(FILE_MOVES, move - 1) or t("unknown_move", number=move)


def type_name(txt: RomText, type_id: int) -> str:
    """Type in the game's own words; ids are mapped as the game does
    (func_800219FC in the decompilation)."""
    if type_id >= 0x1B:
        type_id = 0
    elif type_id >= 0x14:
        type_id -= 0x0B
    return txt.get(FILE_TYPES, type_id) or ""


def mon_types(txt: RomText, mon: Mon) -> list[str]:
    """One or two type names; the game hides the second when equal."""
    ids = mon.types[:1] if mon.types[0] == mon.types[1] else mon.types
    return [name for name in (type_name(txt, i) for i in ids) if name]


def move_type(txt: RomText, move: int) -> str:
    type_id = txt.move_type(move)
    return type_name(txt, type_id) if type_id is not None else ""


def status_name(txt: RomText, status: int, fainted: bool = False) -> str:
    """Status condition in the game's own words (OK, SLEEP, POISON...)."""
    if fainted:
        index = 1
    elif status & 0x07:
        index = 2
    else:
        index = next((i for bit, i in _STATUS_BITS if status & bit), 0)
    return txt.get(FILE_STATUSES, index) or ""
