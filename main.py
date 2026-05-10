"""
Pokémon Stadium Access — live cursor announcer (verification milestone).

Connects to Project64, verifies Stadium is loaded, then polls the
discovered main-menu cursor variable and speaks its value through the
screen reader whenever it changes. Used to map cursor values to menu
options.

Usage:
    python main.py
    Ctrl+C to stop.
"""

import logging
import sys
import time

import config
from memory_reader import MemoryReader
from screen_reader import ScreenReader

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)


def detect_stadium(memory: MemoryReader) -> bool:
    return bool(memory.scan_for_string(b"POKEMON"))


# Stadium (USA) uses ASCII for 0x20-0x7E and a small extended set above
# 0x7F for accented vowels, gender symbols, ligatures, and quotes. Map
# the ones we need; anything unmapped becomes empty so the text reads
# cleanly through NVDA.
# Stadium's exact byte→glyph mapping isn't fully documented for the
# USA build. The PK/Mn ligatures at 0xE0/0xE1 are conventional. For
# accented vowels we cover both the table reported in early docs
# (0x87 = é, etc.) and the Latin-1 values, so whichever Stadium picked
# we still produce a readable char.
EXTENDED_CHARS: dict[int, str] = {
    0x87: "é", 0x88: "è", 0x89: "ê", 0x8A: "ë",
    0x8B: "à", 0x8C: "â", 0x8D: "ù", 0x8E: "û", 0x8F: "ô",
    0x90: "ï", 0x91: "î", 0x92: "ñ", 0x93: "ç",
    0x94: "♂", 0x95: "♀",
    0x96: "¥", 0x97: "×", 0x98: "…",
    0x99: "'", 0x9A: "'", 0x9B: '"', 0x9C: '"',
    0xA0: " ",
    0xE0: "Pk", 0xE1: "Mn",
    0xE8: "è", 0xE9: "é", 0xEA: "ê", 0xEB: "ë",
    0xF1: "ñ", 0xF3: "ó", 0xFA: "ú",
}


# Stadium control codes: bytes that mark string termination vs. ones
# that just space the rendered text. Newlines/scrolls are still part of
# the description in memory but render as spaces for speech.
TERMINATOR_BYTES = {0x00, 0x0C, 0x0D, 0xFE, 0xFF}
WHITESPACE_BYTES = {0x0A, 0x0B}


def decode_byte(b: int) -> str:
    if 0x20 <= b <= 0x7E:
        return chr(b)
    if b in WHITESPACE_BYTES:
        return " "
    return EXTENDED_CHARS.get(b, "")


def is_terminator(b: int) -> bool:
    return b in TERMINATOR_BYTES


def is_text_byte(b: int) -> bool:
    return (0x20 <= b <= 0x7E) or b in EXTENDED_CHARS or b in WHITESPACE_BYTES


def get_description(unswapped: bytes, cursor_offset: int,
                    max_lines: int = 6, max_null_gap: int = 32) -> str:
    """Return the full description containing the cursor byte.

    Stadium descriptions sit in a buffer where lines/segments are
    separated by control bytes (0x00, 0x0C, 0x0D…). We anchor at the
    byte the cursor is inside, walk back to its segment's start, then
    walk forward through adjacent segments separated by short
    terminator runs and concatenate everything.
    """
    if cursor_offset >= len(unswapped):
        return ""

    line_start = cursor_offset
    while line_start > 0 and not is_terminator(unswapped[line_start - 1]):
        line_start -= 1

    parts: list[str] = []
    pos = line_start
    for _ in range(max_lines):
        end = pos
        while end < len(unswapped) and not is_terminator(unswapped[end]):
            end += 1
        if end > pos:
            line_text = "".join(decode_byte(b) for b in unswapped[pos:end]).strip()
            if line_text:
                parts.append(line_text)
        next_pos = end
        while next_pos < len(unswapped) and is_terminator(unswapped[next_pos]):
            next_pos += 1
        if next_pos - end > max_null_gap or next_pos >= len(unswapped):
            break
        if not is_text_byte(unswapped[next_pos]):
            break
        pos = next_pos

    text = " ".join(parts)
    # Stadium descriptions don't use '*'; if it appears it is buffer
    # metadata that follows the real text. Cut at the first '*'.
    text = text.split("*", 1)[0]
    while "  " in text:
        text = text.replace("  ", " ")
    return text.strip()


def main() -> int:
    sr = ScreenReader()
    sr.initialize()

    memory = MemoryReader()
    if not memory.connect():
        sr.speak("No se pudo conectar a Project 64.")
        print("[FAIL] Could not connect to Project64.")
        sr.shutdown()
        return 1

    print(f"[OK] Connected. RDRAM at 0x{memory.rdram_base:016X}")

    if not detect_stadium(memory):
        sr.speak("Project 64 conectado pero no se detectó Pokémon Stadium. Carga la ROM.")
        print("[!!] Stadium not detected.")
        memory.disconnect()
        sr.shutdown()
        return 1

    # Stadium's menu description buffer lives in this region; the cursor
    # byte (0x081722) is *inside* the active description string. So we
    # read a generous block, un-word-swap, locate the cursor byte in the
    # unswapped buffer, then scan backward/forward from there to the
    # surrounding string boundaries (null bytes).
    block_addr = 0x081000
    block_size = 4096
    cursor_addr = config.MAIN_MENU_CURSOR_ADDR
    # In a word-swapped layout, byte at raw address A lands in the
    # unswapped stream at offset (A XOR 3) relative to the word-aligned
    # block start.
    cursor_offset = (cursor_addr ^ 3) - block_addr
    sr.speak("Stadium detectado. Leyendo descripción del menú.")
    print(
        f"[OK] block 0x{block_addr:06X}+{block_size}, "
        f"cursor byte at unswapped offset {cursor_offset}. Ctrl+C to stop."
    )

    last_text: str | None = None
    try:
        while True:
            data = memory.read_bytes(block_addr, block_size)
            if data and cursor_offset < len(data):
                unswapped = bytearray()
                for i in range(0, len(data), 4):
                    chunk = data[i:i + 4]
                    unswapped.extend(reversed(chunk))

                text = get_description(bytes(unswapped), cursor_offset)
                if text and text != last_text:
                    print(f"  {text}")
                    sr.speak(text, interrupt=True)
                    last_text = text
            time.sleep(config.CURSOR_POLL_INTERVAL)
    except KeyboardInterrupt:
        print("\nStopped.")

    memory.disconnect()
    sr.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
