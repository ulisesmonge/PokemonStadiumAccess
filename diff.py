"""
Memory-diff explorer: find addresses that change when you perform a
specific in-game action.

Workflow:
    1. Put Pokémon Stadium in a known state (e.g., main menu, cursor on
       the first option, no animations on screen).
    2. Run this script and press Enter for the initial snapshot.
    3. Perform ONE specific action in the game (e.g., press Down once).
       Wait a moment for any animation to settle.
    4. Press Enter for the next snapshot. The script lists changed bytes
       with "cursor-like" candidates (small delta) ranked first.
    5. Repeat the same action; addresses that change in EVERY iteration
       are very likely the cursor / screen-state variable.
    6. Press 'q' + Enter to quit.

Usage:
    python diff.py
"""

import sys
from typing import Optional

from memory_reader import MemoryReader

# RDRAM is 4 MB. We sample it in 1 MB chunks; reading all of it is fine
# for one snapshot but the per-chunk loop keeps memory pressure modest.
REGIONS: list[tuple[int, int]] = [
    (0x000000, 0x100000),
    (0x100000, 0x200000),
    (0x200000, 0x300000),
    (0x300000, 0x400000),
]


def take_snapshot(memory: MemoryReader) -> dict[tuple[int, int], bytes]:
    snap: dict[tuple[int, int], bytes] = {}
    for start, end in REGIONS:
        data = memory.read_bytes(start, end - start)
        if data:
            snap[(start, end)] = data
    return snap


def diff_snapshots(
    old: dict[tuple[int, int], bytes],
    new: dict[tuple[int, int], bytes],
) -> list[tuple[int, int, int]]:
    """Return list of (rdram_offset, old_byte, new_byte) for differing bytes."""
    out: list[tuple[int, int, int]] = []
    for (start, end), old_data in old.items():
        new_data = new.get((start, end))
        if not new_data:
            continue
        for i in range(min(len(old_data), len(new_data))):
            if old_data[i] != new_data[i]:
                out.append((start + i, old_data[i], new_data[i]))
    return out


def is_cursor_like(old_v: int, new_v: int) -> bool:
    # Small absolute delta = looks like an index/counter.
    # Wrap-around (255 -> 0, 0 -> 255 etc.) is also typical for menu cursors.
    delta = new_v - old_v
    return abs(delta) <= 5 or (old_v - new_v) % 256 in (1, 2, 3, 4, 5)


def main() -> int:
    memory = MemoryReader()
    if not memory.connect():
        print("[FAIL] Could not connect to Project64.")
        return 1
    print(f"[OK] Connected. RDRAM at 0x{memory.rdram_base:016X}")
    print()
    print("Workflow:")
    print(" - Pon el juego en una pantalla estable con el cursor en una")
    print("   posición conocida (sin animaciones en curso).")
    print(" - Cada iteración: realiza UNA acción concreta y repetible")
    print("   (por ejemplo, pulsar Abajo una sola vez).")
    print(" - Repite la misma acción varias iteraciones para confirmar")
    print("   qué dirección cambia consistentemente.")
    print()

    input(">>> Pulsa Enter para el snapshot inicial: ")
    prev = take_snapshot(memory)
    consistent: Optional[set[int]] = None
    iteration = 0

    while True:
        iteration += 1
        choice = input(
            f"\n[Iter {iteration}] Realiza la acción y pulsa Enter "
            "(escribe 'q' + Enter para salir): "
        ).strip().lower()
        if choice == "q":
            break

        now = take_snapshot(memory)
        changes = diff_snapshots(prev, now)
        addrs_now = {a for a, _, _ in changes}

        # Track addresses that changed in *every* iteration so far.
        consistent = addrs_now if consistent is None else (consistent & addrs_now)

        cursor_like_now = [
            (a, ov, nv) for (a, ov, nv) in changes if is_cursor_like(ov, nv)
        ]
        consistent_cursor_like = [
            (a, ov, nv) for (a, ov, nv) in cursor_like_now if a in consistent
        ]

        print(f"  Cambios totales: {len(changes)} bytes")
        print(f"  Direcciones que cambiaron en TODAS las iteraciones: {len(consistent)}")
        print(f"  Candidatos delta-pequeño consistentes: {len(consistent_cursor_like)}")

        if consistent_cursor_like:
            print("\n  >>> Mejores candidatos (cambian SIEMPRE, delta pequeño): <<<")
            for addr, ov, nv in sorted(consistent_cursor_like)[:30]:
                d = nv - ov
                print(f"    0x{addr:06X}: {ov:3d} -> {nv:3d}  (delta {d:+d})")
            if len(consistent_cursor_like) > 30:
                print(f"    ... ({len(consistent_cursor_like) - 30} más)")
        elif cursor_like_now:
            print("\n  Sin consistentes aún — muestra los candidatos del último diff:")
            for addr, ov, nv in cursor_like_now[:20]:
                d = nv - ov
                print(f"    0x{addr:06X}: {ov:3d} -> {nv:3d}  (delta {d:+d})")
            if len(cursor_like_now) > 20:
                print(f"    ... ({len(cursor_like_now) - 20} más)")

        prev = now

    memory.disconnect()
    print("\nDone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
