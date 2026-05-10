"""
Pokémon Stadium Access — connection-validation milestone.

Connects to Project64, confirms RDRAM is readable, and reports whether a
Pokémon Stadium ROM appears to be loaded. The N64 ROM header (with the
title) lives in cartridge ROM space, not RDRAM, so we cannot read the
title at a fixed offset. Instead we search for the literal string
"POKEMON" in RDRAM as a real "is the game running?" signal.

Usage:
    python main.py
"""

import logging
import sys

from memory_reader import MemoryReader
from screen_reader import ScreenReader

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)


def diagnostic_dump(memory: MemoryReader, addr: int, size: int) -> None:
    data = memory.read_bytes(addr, size)
    if data:
        hexstr = " ".join(f"{b:02X}" for b in data)
        print(f"[diag] RDRAM[0x{addr:08X}..+{size}]: {hexstr}")


def detect_stadium(memory: MemoryReader) -> list[int]:
    # Stadium uses tile-based text rendering, so most on-screen text is NOT
    # stored as ASCII in RAM — but the ROM header field "POKEMON STADIUM"
    # can end up in RDRAM after the game loads. scan_for_string searches both
    # plain and word-swapped (PJ64 host byte order) variants and returns the
    # RDRAM offsets where it matched.
    return memory.scan_for_string(b"POKEMON")


def show_match_context(memory: MemoryReader, addresses: list[int]) -> None:
    for addr in addresses[:20]:
        ctx_start = max(0, addr - 8)
        ctx = memory.read_bytes(ctx_start, 40)
        if not ctx:
            continue
        hex_part = " ".join(f"{b:02X}" for b in ctx)
        text_part = "".join(chr(b) if 0x20 <= b <= 0x7E else "." for b in ctx)
        # Word-swapped view (un-swap each 4-byte group)
        ws = bytearray()
        for i in range(0, len(ctx), 4):
            chunk = ctx[i:i + 4]
            ws.extend(reversed(chunk))
        ws_text = "".join(chr(b) if 0x20 <= b <= 0x7E else "." for b in ws)
        print(f"  0x{addr:08X}: {hex_part}")
        print(f"             plain : {text_part}")
        print(f"             ws    : {ws_text}")
    if len(addresses) > 20:
        print(f"  ... and {len(addresses) - 20} more match(es)")


def main() -> int:
    sr = ScreenReader()
    if sr.initialize():
        print("[OK] Screen reader detected")
    else:
        print("[!!] No screen reader detected — using console output")

    memory = MemoryReader()
    if not memory.connect():
        sr.speak(
            "No se pudo conectar a Project 64. "
            "Verifica que esté abierto y prueba ejecutando como administrador."
        )
        print("[FAIL] Could not connect to Project64.")
        sr.shutdown()
        return 1

    print(f"[OK] Connected to Project64 (RDRAM at 0x{memory.rdram_base:016X})")
    diagnostic_dump(memory, 0x000000, 16)

    matches = detect_stadium(memory)
    if matches:
        msg = (
            f"Conectado a Project 64. Pokémon Stadium detectado: "
            f"{len(matches)} coincidencias de POKEMON en RDRAM."
        )
        print(f"[OK] 'POKEMON' found at {len(matches)} address(es):")
        show_match_context(memory, matches)
    else:
        msg = (
            "Conectado a Project 64. La RDRAM responde, pero no se detectó "
            "Pokémon Stadium. Carga la ROM y vuelve a ejecutar."
        )
        print("[!!] No Stadium signature in RDRAM — is the ROM loaded?")

    sr.speak(msg)
    memory.disconnect()
    sr.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
