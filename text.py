"""
Game text: decoding and lookup of strings in Stadium's text archive.

The archive ("textdata", ROM offset 0x783760) holds 46 string tables.
Names that never change (species, moves, statuses...) are read straight
from the ROM file, which works no matter what the game has loaded.
Strings the game has already formatted are read from RAM elsewhere and
only decoded here.
"""

import glob
import os
import zipfile
from typing import Optional

from userdata import t

TEXT_ARCHIVE_ROM = 0x783760
MOVE_TABLE_ROM = 0x73700     # D_80072B00: 6 bytes per move, type at +3

# String-table file numbers inside the archive.
FILE_BATTLE_MESSAGES = 30
FILE_SPECIES = 36      # index = species - 1
FILE_MOVES = 37        # index = move id - 1
FILE_TYPES = 38
FILE_ITEMS = 39
FILE_STATUSES = 41     # index = status code

_SPECIAL = {
    0x0A: " ", 0x0B: " ",
    0xA9: t("male"), 0xBE: t("female"),
    0xA5: "¥", 0xB7: "·", 0xD7: "×",
    0xE0: "Pk", 0xE1: "Mn",
}


def decode(data: bytes) -> str:
    """Game bytes -> speakable text. Stops at the first NUL."""
    out = []
    for b in data:
        if b == 0:
            break
        if b in _SPECIAL:
            out.append(_SPECIAL[b])
        elif 0x20 <= b <= 0x7E:
            out.append(chr(b))
        elif b >= 0xA0:
            out.append(bytes([b]).decode("latin-1"))
    return " ".join("".join(out).split())


def _to_z64(rom: bytes) -> bytes:
    """Normalise a ROM image to big-endian (.z64) order."""
    magic = rom[:4]
    if magic == b"\x80\x37\x12\x40":
        return rom
    data = bytearray(rom)
    if magic == b"\x37\x80\x40\x12":      # .v64, byte-swapped
        data[0::2], data[1::2] = data[1::2], data[0::2]
    elif magic == b"\x40\x12\x37\x80":    # .n64, word-swapped
        for i in range(4):
            data[i::4] = rom[3 - i::4]
    else:
        raise ValueError("Not an N64 ROM")
    return bytes(data)


def _load_rom_file(path: str) -> Optional[bytes]:
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for name in z.namelist():
                if name.lower().endswith((".z64", ".n64", ".v64", ".rom")):
                    return z.read(name)
        return None
    with open(path, "rb") as f:
        return f.read()


def find_rom(rom_dir: str, title: bytes = b"POKEMON STADIUM") -> Optional[bytes]:
    """First ROM in rom_dir whose header title starts with `title`."""
    paths = []
    for ext in ("z64", "n64", "v64", "rom", "zip"):
        paths += glob.glob(os.path.join(rom_dir, f"*.{ext}"))
    for path in sorted(paths):
        try:
            raw = _load_rom_file(path)
            if not raw:
                continue
            rom = _to_z64(raw)
        except (OSError, ValueError, zipfile.BadZipFile):
            continue
        if rom[0x20:0x34].strip() == title:
            return rom
    return None


class RomText:
    """String tables read from the ROM image."""

    def __init__(self, rom: bytes, archive: int = TEXT_ARCHIVE_ROM) -> None:
        self._rom = rom
        self._base = archive
        self.num_files = self._u32(archive + 0xC)
        if not 0 < self.num_files < 256:
            raise ValueError("Text archive not found in ROM")

    def _u32(self, off: int) -> int:
        return int.from_bytes(self._rom[off:off + 4], "big")

    def _file(self, n: int) -> Optional[int]:
        if not 0 <= n < self.num_files:
            return None
        return self._base + self._u32(self._base + 0x10 + n * 0x10)

    def count(self, file_no: int) -> int:
        f = self._file(file_no)
        return self._u32(f) if f is not None else 0

    def raw(self, file_no: int, index: int) -> Optional[bytes]:
        f = self._file(file_no)
        if f is None or not 0 <= index < self._u32(f):
            return None
        start = f + self._u32(f + 4 + 4 * index)
        end = self._rom.find(b"\x00", start)
        return self._rom[start:end]

    def move_type(self, move: int) -> Optional[int]:
        """Type id of a move, from the game's move table."""
        if not 1 <= move <= 165:
            return None
        return self._rom[MOVE_TABLE_ROM + (move - 1) * 6 + 3]

    def get(self, file_no: int, index: int) -> Optional[str]:
        r = self.raw(file_no, index)
        return decode(r) if r is not None else None
