"""
Find a cursor variable via two-axis round-trip movement.

A real cursor responds to both horizontal AND vertical motion. A toggle
that flickers in noise might happen to return to its original value
between two snapshots, but it won't reliably change to *different*
values when you press Right vs when you press Down.

Snapshots taken (5 total):
    s1: cursor at A
    s2: cursor at B  (after Right)
    s3: cursor back at A  (after Left)
    s4: cursor at C  (after Down)
    s5: cursor back at A  (after Up)

Reports three lists:
    BOTH — strongest. Address responds to R/L AND U/D, with B != C.
    RL   — responds only to Right/Left (likely a column variable).
    UD   — responds only to Up/Down (likely a row variable).

Pick a starting position with neighbours in all four directions.

Usage:
    python diff.py
"""

import sys

from memory_reader import MemoryReader

REGIONS: list[tuple[int, int]] = [
    (0x000000, 0x100000),
    (0x100000, 0x200000),
    (0x200000, 0x300000),
    (0x300000, 0x400000),
]


def snapshot(memory: MemoryReader) -> dict[tuple[int, int], bytes]:
    snap: dict[tuple[int, int], bytes] = {}
    for start, end in REGIONS:
        data = memory.read_bytes(start, end - start)
        if data:
            snap[(start, end)] = data
    return snap


def main() -> int:
    memory = MemoryReader()
    if not memory.connect():
        print("[FAIL] Could not connect to Project64.")
        return 1
    print(f"[OK] Connected. RDRAM at 0x{memory.rdram_base:016X}")
    print()
    print("Cinco snapshots:")
    print("  1. Cursor en A")
    print("  2. Derecha (cursor en B)")
    print("  3. Izquierda (cursor de vuelta en A)")
    print("  4. Abajo (cursor en C)")
    print("  5. Arriba (cursor de vuelta en A)")
    print()
    print("Elige una posición A con vecinos a izquierda, derecha, arriba y abajo.")
    print("TIP: pausa Project64 con F2 antes de cada snapshot.")
    print()

    input("Cursor en A — Enter snap 1: ")
    s1 = snapshot(memory)

    input("Derecha hecho — Enter snap 2: ")
    s2 = snapshot(memory)

    input("Izquierda hecho (en A otra vez) — Enter snap 3: ")
    s3 = snapshot(memory)

    input("Abajo hecho — Enter snap 4: ")
    s4 = snapshot(memory)

    input("Arriba hecho (en A otra vez) — Enter snap 5: ")
    s5 = snapshot(memory)

    both: list[tuple[int, int, int, int]] = []
    rl: list[tuple[int, int, int]] = []
    ud: list[tuple[int, int, int]] = []

    for key, b1 in s1.items():
        b2 = s2.get(key)
        b3 = s3.get(key)
        b4 = s4.get(key)
        b5 = s5.get(key)
        if not (b2 and b3 and b4 and b5):
            continue
        start = key[0]
        n = min(len(b1), len(b2), len(b3), len(b4), len(b5))
        for i in range(n):
            v1, v2, v3, v4, v5 = b1[i], b2[i], b3[i], b4[i], b5[i]
            responds_rl = (v1 == v3 and v1 != v2)
            responds_ud = (v1 == v5 and v1 != v4)
            if responds_rl and responds_ud and v2 != v4:
                both.append((start + i, v1, v2, v4))
            elif responds_rl:
                rl.append((start + i, v1, v2))
            elif responds_ud:
                ud.append((start + i, v1, v4))

    both.sort(key=lambda c: abs(c[2] - c[1]) + abs(c[3] - c[1]))
    rl.sort(key=lambda c: abs(c[2] - c[1]))
    ud.sort(key=lambda c: abs(c[2] - c[1]))

    print(f"\nBOTH={len(both)} RL={len(rl)} UD={len(ud)}\n")
    print("BOTH (top 3):")
    for addr, v1, v2, v4 in both[:3]:
        print(f"  0x{addr:06X} A={v1} R={v2} D={v4}")
    print("RL (top 3):")
    for addr, v1, v2 in rl[:3]:
        print(f"  0x{addr:06X} {v1}<->{v2}")
    print("UD (top 3):")
    for addr, v1, v4 in ud[:3]:
        print(f"  0x{addr:06X} {v1}<->{v4}")

    memory.disconnect()
    return 0


if __name__ == "__main__":
    sys.exit(main())
