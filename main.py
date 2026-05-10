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


def detect_stadium(memory: MemoryReader) -> bool:
    # Stadium uses tile-based text rendering, so most on-screen text is NOT
    # stored as ASCII in RAM — but the ROM header field "POKEMON STADIUM"
    # *can* end up in RDRAM after the game loads, depending on what data
    # it copies. We try plain and word-swapped (PJ64's host byte order).
    return bool(memory.scan_for_string(b"POKEMON"))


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

    if detect_stadium(memory):
        msg = "Conectado a Project 64. Pokémon Stadium detectado en memoria."
        print(f"[OK] Stadium detected in RDRAM")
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
