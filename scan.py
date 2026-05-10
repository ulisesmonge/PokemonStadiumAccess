"""
Exploratory scan of Project64 RDRAM for ASCII menu/UI strings.

Pokémon Stadium stores its 4 MB of RDRAM word-swapped (host byte order),
so any ASCII string the game keeps in RAM only renders correctly after
un-swapping each 4-byte group. This script searches for many candidate
strings at once and prints each hit with a word-swapped context view.

Usage:
    python scan.py             # scan a default list of menu/UI words
    python scan.py WORD ...    # scan only the given words

Run it on different screens (main menu, Free Battle, Pokémon select,
etc.) and report what hits — that tells us which UI elements live as
plain ASCII in RAM and which we still need to reverse-engineer from
the tile system.
"""

import sys
from typing import Iterable

from memory_reader import MemoryReader

DEFAULT_TERMS: list[bytes] = [
    # Main menu options (all-caps, mixed-case, lowercase variants)
    b"GALLERY", b"BATTLE", b"STADIUM", b"FREE BATTLE",
    b"KIDS CLUB", b"EVENT", b"GYM LEADER", b"GAME BOY",
    b"RENTAL", b"PROF", b"PROFILE",
    # Common UI words
    b"CONTINUE", b"SELECT", b"PRESS", b"START",
    b"OPTIONS", b"EXIT", b"BACK", b"CANCEL", b"ENTER",
    b"YES", b"NO", b"OK",
    # Battle / status
    b"HP", b"LV", b"LEVEL", b"PP", b"ATTACK", b"DEFENSE",
    b"FAINT", b"WIN", b"LOSE",
    # Pokémon-related
    b"POKEMON", b"PIKACHU", b"CHARIZARD", b"BLASTOISE", b"VENUSAUR",
    b"MEWTWO", b"MEW",
    # Game Boy game names (we already know these hit)
    b"RED", b"BLUE", b"GREEN", b"YELLOW",
]


def word_unswap(data: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(data), 4):
        chunk = data[i:i + 4]
        out.extend(reversed(chunk))
    return bytes(out)


def render_ascii(data: bytes) -> str:
    return "".join(chr(b) if 0x20 <= b <= 0x7E else "." for b in data)


def show_hit(memory: MemoryReader, addr: int) -> None:
    ctx = memory.read_bytes(max(0, addr - 8), 56)
    if not ctx:
        return
    ws_text = render_ascii(word_unswap(ctx))
    print(f"  0x{addr:08X} | ws: {ws_text}")


def scan(memory: MemoryReader, terms: Iterable[bytes]) -> None:
    found: dict[bytes, list[int]] = {}
    for term in terms:
        hits = memory.scan_for_string(term)
        if hits:
            found[term] = hits

    if not found:
        print("No matches found for any of the search terms.")
        return

    # Sort by hit count descending — most-frequent strings tend to be
    # part of larger structures (menus, name tables) worth investigating.
    print(f"\nFound matches for {len(found)} term(s):\n")
    for term, hits in sorted(found.items(), key=lambda kv: -len(kv[1])):
        label = term.decode("ascii", errors="replace")
        print(f"=== '{label}' — {len(hits)} hit(s) ===")
        for addr in hits[:6]:
            show_hit(memory, addr)
        if len(hits) > 6:
            print(f"  ... and {len(hits) - 6} more")
        print()


def main() -> int:
    if len(sys.argv) > 1:
        terms = [arg.encode("ascii", errors="replace") for arg in sys.argv[1:]]
    else:
        terms = DEFAULT_TERMS

    memory = MemoryReader()
    if not memory.connect():
        print("[FAIL] Could not connect to Project64.")
        return 1
    print(f"[OK] Connected. RDRAM at 0x{memory.rdram_base:016X}")

    scan(memory, terms)

    memory.disconnect()
    return 0


if __name__ == "__main__":
    sys.exit(main())
