"""
Memory-diff explorer with noise filtering.

Stadium's main menu is full of background animations (idle Pokémon
sprites, frame counters, RNG, sound buffers). A naive diff returns
thousands of "candidates" because every counter ticks each frame.

This script handles that with two filters:

  1. **Baseline noise pass.** First we take several snapshots while you
     do *nothing* in the game. Any byte that changes in those snapshots
     is added to a noise set and excluded from later analysis.

  2. **Few-unique-values ranking.** A real menu cursor takes only as
     many distinct values as there are options on the screen — usually
     under 16. Animation counters cycle through dozens of values. After
     each action iteration we rank candidates by how few distinct
     values they have taken.

Workflow:
  1. Put the game in a known stable state (cursor in known position).
  2. **TIP:** pause Project64 (default hotkey: F2) before each snapshot.
     With the emulator paused, animation counters freeze too — the
     diff becomes much cleaner.
  3. Run the script and follow its prompts.

Usage:
    python diff.py
"""

import sys
from collections import defaultdict
from typing import Optional

from memory_reader import MemoryReader

REGIONS: list[tuple[int, int]] = [
    (0x000000, 0x100000),
    (0x100000, 0x200000),
    (0x200000, 0x300000),
    (0x300000, 0x400000),
]

BASELINE_COUNT = 3
# Cursor variables almost never take more distinct values than the menu
# has options. 16 is a safe upper bound for any Stadium menu.
MAX_LIKELY_MENU_SIZE = 16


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
    out: list[tuple[int, int, int]] = []
    for (start, end), old_data in old.items():
        new_data = new.get((start, end))
        if not new_data:
            continue
        for i in range(min(len(old_data), len(new_data))):
            if old_data[i] != new_data[i]:
                out.append((start + i, old_data[i], new_data[i]))
    return out


def show_candidates(
    addr_values: dict[int, list[int]],
    addr_changes: dict[int, int],
    iteration: int,
    cap: int = 30,
) -> None:
    consistent = [a for a, c in addr_changes.items() if c == iteration]
    ranked: list[tuple[int, int, list[int]]] = []
    for addr in consistent:
        vals = addr_values[addr]
        unique_count = len(set(vals))
        if unique_count <= MAX_LIKELY_MENU_SIZE:
            ranked.append((unique_count, addr, vals))
    ranked.sort()

    print(f"  Consistentes (cambian en TODAS las {iteration} iteraciones): {len(consistent)}")
    print(f"  Con <= {MAX_LIKELY_MENU_SIZE} valores únicos: {len(ranked)}")

    if not ranked:
        return

    print(f"\n  >>> Mejores candidatos (sin ruido, consistentes, pocos valores únicos): <<<")
    for unique_count, addr, vals in ranked[:cap]:
        seen = sorted(set(vals))
        last_delta = vals[-1] - vals[-2] if len(vals) >= 2 else 0
        seen_repr = seen if len(seen) <= 10 else seen[:10] + ["..."]
        print(
            f"    0x{addr:06X}: valores únicos={seen_repr}  "
            f"(último delta {last_delta:+d})"
        )
    if len(ranked) > cap:
        print(f"    ... ({len(ranked) - cap} más)")


def main() -> int:
    memory = MemoryReader()
    if not memory.connect():
        print("[FAIL] Could not connect to Project64.")
        return 1
    print(f"[OK] Connected. RDRAM at 0x{memory.rdram_base:016X}")

    print()
    print("=" * 60)
    print("FASE 1 — BASELINE (mide el RUIDO de animaciones)")
    print("=" * 60)
    print(f"Vas a tomar {BASELINE_COUNT} snapshots SIN tocar el juego.")
    print("Cualquier byte que cambie en esta fase se considera ruido y se")
    print("excluirá del análisis de la fase 2.")
    print()
    print("TIP: pausa Project64 con F2 antes de cada snapshot — con el")
    print("emulador pausado las animaciones se congelan y casi no hay ruido.")
    print()

    snaps = []
    for i in range(BASELINE_COUNT):
        input(f">>> Enter para baseline #{i + 1} (NO hagas nada en el juego): ")
        snaps.append(take_snapshot(memory))

    noise: set[int] = set()
    for i in range(1, len(snaps)):
        for addr, _, _ in diff_snapshots(snaps[i - 1], snaps[i]):
            noise.add(addr)
    print(f"\nRuido capturado: {len(noise)} direcciones excluidas.")

    print()
    print("=" * 60)
    print("FASE 2 — ACCIÓN (mueve el cursor)")
    print("=" * 60)
    print("Para cada iteración: realiza UNA acción específica en el juego")
    print("(ej: pulsar Abajo una vez, o Derecha una vez). Repite la misma")
    print("acción cada iteración para que el cursor recorra el menú.")
    print()
    print("TIP: si pausaste el juego con F2, despausa brevemente, pulsa la")
    print("dirección, y vuelve a pausar antes de tomar el snapshot.")
    print()

    addr_values: dict[int, list[int]] = defaultdict(list)
    addr_changes: dict[int, int] = defaultdict(int)
    prev = snaps[-1]
    iteration = 0

    while True:
        iteration += 1
        cmd = input(
            f"\n[Acción #{iteration}] Hazla en el juego y pulsa Enter "
            "(q + Enter = salir): "
        ).strip().lower()
        if cmd == "q":
            break

        now = take_snapshot(memory)
        changes = diff_snapshots(prev, now)
        prev = now
        clean = [c for c in changes if c[0] not in noise]

        for addr, ov, nv in clean:
            if not addr_values[addr]:
                addr_values[addr].append(ov)
            addr_values[addr].append(nv)
            addr_changes[addr] += 1

        print(f"  Cambios totales: {len(changes)}, sin ruido: {len(clean)}")
        show_candidates(addr_values, addr_changes, iteration)

    final_iters = max(iteration - 1, 0)
    if final_iters > 0:
        print()
        print("=" * 60)
        print(f"RESUMEN FINAL — {final_iters} iteraciones de acción")
        print("=" * 60)
        finalists: list[tuple[int, int, list[int]]] = []
        for addr, count in addr_changes.items():
            if count == final_iters:
                vals = addr_values[addr]
                finalists.append((len(set(vals)), addr, vals))
        finalists.sort()
        for unique_count, addr, vals in finalists[:30]:
            seen = sorted(set(vals))
            print(
                f"  0x{addr:06X}: {len(vals) - 1} cambios, "
                f"{unique_count} valores únicos = {seen}"
            )
        if not finalists:
            print("Sin candidatos consistentes — prueba con más iteraciones,")
            print("o pausa el juego entre snapshots para reducir el ruido.")

    memory.disconnect()
    return 0


if __name__ == "__main__":
    sys.exit(main())
