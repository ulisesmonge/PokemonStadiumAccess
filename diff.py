"""
Memory-diff explorer with noise filtering, log file, and NVDA voice.

Stadium's main menu has many background animations that swamp a naive
diff. This script handles that with two filters:

  1. Baseline noise pass — N initial snapshots while the user does
     nothing in the game. Any byte that changes during them is excluded.
  2. Few-unique-values ranking — a real menu cursor takes only as many
     distinct values as there are options on screen. Animation
     counters cycle through dozens of values. Ranking by distinct-value
     count separates them cleanly.

Output goes to two places so the user does not have to scroll the
terminal with NVDA:

  * `diff_log.txt` — a plain-text file in the working directory with
    every detail. Open it in Notepad after running.
  * NVDA voice — short summary lines at each phase boundary so the
    user knows progress without looking at the terminal.

Usage:
    python diff.py
"""

from __future__ import annotations

import sys
from collections import defaultdict
from typing import Optional

from memory_reader import MemoryReader
from screen_reader import ScreenReader

LOG_FILE = "diff_log.txt"

REGIONS: list[tuple[int, int]] = [
    (0x000000, 0x100000),
    (0x100000, 0x200000),
    (0x200000, 0x300000),
    (0x300000, 0x400000),
]

BASELINE_COUNT = 3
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


def main() -> int:
    sr = ScreenReader()
    sr.initialize()

    memory = MemoryReader()
    if not memory.connect():
        sr.speak(
            "No se pudo conectar a Project 64. "
            "Verifica que esté abierto."
        )
        print("[FAIL] Could not connect to Project64.")
        sr.shutdown()
        return 1

    log = open(LOG_FILE, "w", encoding="utf-8")

    def logp(*args: object) -> None:
        log.write(" ".join(str(a) for a in args) + "\n")
        log.flush()

    print(f"[OK] Connected. RDRAM at 0x{memory.rdram_base:016X}")
    print(f"[OK] Detalles en {LOG_FILE}. Abrelo con Notepad al terminar.")
    print()
    sr.speak("Conectado a Project 64. Inicia fase baseline.")

    logp(f"=== diff.py — RDRAM at 0x{memory.rdram_base:016X} ===\n")
    logp(f"REGIONS: {REGIONS}")
    logp(f"BASELINE_COUNT: {BASELINE_COUNT}")
    logp(f"MAX_LIKELY_MENU_SIZE: {MAX_LIKELY_MENU_SIZE}")
    logp("")

    print("FASE 1 — BASELINE")
    print(f"Toma {BASELINE_COUNT} snapshots SIN tocar el juego.")
    print("TIP: pausa Project64 con F2 antes de cada snapshot.")
    print()

    snaps = []
    for i in range(BASELINE_COUNT):
        input(f"Pulsa Enter para baseline {i + 1}/{BASELINE_COUNT}: ")
        snaps.append(take_snapshot(memory))

    noise: set[int] = set()
    for i in range(1, len(snaps)):
        for addr, _, _ in diff_snapshots(snaps[i - 1], snaps[i]):
            noise.add(addr)

    msg_baseline = f"Baseline completo. {len(noise)} direcciones de ruido excluidas."
    print(msg_baseline)
    sr.speak(msg_baseline)
    logp(f"=== BASELINE complete: {len(noise)} noise addresses ===")
    logp("")

    print()
    print("FASE 2 — ACCIONES")
    print("Cada iteración: realiza UNA acción en el juego y pulsa Enter.")
    print("Termina con 'q' + Enter.")
    print()

    addr_values: dict[int, list[int]] = defaultdict(list)
    addr_changes: dict[int, int] = defaultdict(int)
    prev = snaps[-1]
    iteration = 0

    while True:
        iteration += 1
        cmd = input(f"Acción #{iteration} (Enter / q): ").strip().lower()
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

        consistent_addrs = [a for a, c in addr_changes.items() if c == iteration]
        ranked: list[tuple[int, int, list[int]]] = []
        for addr in consistent_addrs:
            vals = addr_values[addr]
            unique_count = len(set(vals))
            if unique_count <= MAX_LIKELY_MENU_SIZE:
                ranked.append((unique_count, addr, vals))
        ranked.sort()

        msg = (
            f"Iteración {iteration}: {len(clean)} cambios sin ruido, "
            f"{len(ranked)} candidatos."
        )
        print("  " + msg)
        sr.speak(msg)

        logp(f"=== Iteration {iteration} ===")
        logp(f"Total changes: {len(changes)}")
        logp(f"Clean changes (noise removed): {len(clean)}")
        logp(f"Consistent addresses (changed every iteration): {len(consistent_addrs)}")
        logp(f"Strong candidates (consistent + <= {MAX_LIKELY_MENU_SIZE} unique values): {len(ranked)}")
        for unique_count, addr, vals in ranked[:30]:
            seen = sorted(set(vals))
            logp(f"  0x{addr:06X}: {unique_count} unique values = {seen}")
        if len(ranked) > 30:
            logp(f"  ... and {len(ranked) - 30} more")
        logp("")

    final_iters = max(iteration - 1, 0)
    finalists: list[tuple[int, int, list[int]]] = []
    if final_iters > 0:
        for addr, count in addr_changes.items():
            if count == final_iters:
                vals = addr_values[addr]
                finalists.append((len(set(vals)), addr, vals))
        finalists.sort()

    logp("=" * 60)
    logp(f"FINAL SUMMARY — {final_iters} action iteration(s)")
    logp("=" * 60)
    if finalists:
        for unique_count, addr, vals in finalists[:50]:
            seen = sorted(set(vals))
            logp(
                f"  0x{addr:06X}: {len(vals) - 1} changes, "
                f"{unique_count} unique values = {seen}"
            )
        if len(finalists) > 50:
            logp(f"  ... and {len(finalists) - 50} more")
    else:
        logp("No consistent candidates found.")

    if finalists:
        best_unique, best_addr, _ = finalists[0]
        msg_final = (
            f"Análisis completo. {len(finalists)} candidatos. "
            f"Mejor: dirección hex {best_addr:06X} con {best_unique} valores únicos. "
            f"Detalles en diff log dot t x t."
        )
        print(f"\n[OK] Best: 0x{best_addr:06X} ({best_unique} unique values)")
        print(f"     {len(finalists)} total candidates. See {LOG_FILE}.")
    else:
        msg_final = (
            "Análisis completo. No se encontraron candidatos consistentes. "
            "Revisa diff log dot t x t."
        )
        print(f"\n[!!] No consistent candidates. See {LOG_FILE}.")

    sr.speak(msg_final)
    log.close()
    memory.disconnect()
    sr.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
