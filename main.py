"""
Pokémon Stadium Access — hello-world milestone.

Connects to Project64, reads the ROM title from RDRAM, and announces it
through the active screen reader.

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

    title_bytes = memory.read_bytes(0x20, 20)
    if title_bytes:
        title = title_bytes.decode("ascii", errors="ignore").strip("\x00").strip()
        msg = f"Conectado a Project 64. ROM detectada: {title}"
        print(f"[OK] {msg}")
        sr.speak(msg)
    else:
        sr.speak(
            "Conectado a Project 64, pero no se pudo leer el título de la ROM. "
            "Carga un juego primero."
        )
        print("[!!] Could not read ROM title (no game loaded?)")

    memory.disconnect()
    sr.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
