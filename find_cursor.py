"""
Memory differ for Pokemon Stadium menu exploration.

Usage:
  1. Run this script while on the main menu
  2. It takes a snapshot
  3. Press Enter, then move the cursor in the game
  4. Press Enter again to see what changed
  5. Repeat to narrow down cursor/menu addresses
"""
import time
import struct
from memory_reader import MemoryReader


def wordswap_text(data):
    if not data:
        return ""
    unswapped = bytearray()
    for i in range(0, len(data), 4):
        chunk = data[i:i+4]
        unswapped.extend(reversed(chunk))
    text = ""
    for b in unswapped:
        if 0x20 <= b <= 0x7E:
            text += chr(b)
        elif b == 0:
            text += "."
        else:
            text += f"[{b:02X}]"
    return text


def take_snapshot(m, regions):
    """Take a snapshot of specified memory regions."""
    snapshot = {}
    for start, end in regions:
        data = m.read_bytes(start, end - start)
        if data:
            snapshot[(start, end)] = data
    return snapshot


def diff_snapshots(old, new):
    """Find all byte differences between two snapshots."""
    changes = []
    for (start, end), old_data in old.items():
        new_data = new.get((start, end))
        if not new_data:
            continue
        for i in range(min(len(old_data), len(new_data))):
            if old_data[i] != new_data[i]:
                addr = start + i
                changes.append((addr, old_data[i], new_data[i]))
    return changes


def group_changes(changes, gap=16):
    """Group nearby changes."""
    if not changes:
        return []
    groups = [[changes[0]]]
    for c in changes[1:]:
        if c[0] - groups[-1][-1][0] <= gap:
            groups[-1].append(c)
        else:
            groups.append([c])
    return groups


def main():
    m = MemoryReader()
    if not m.connect():
        print("Failed to connect to Project64!")
        return

    print(f"Connected. RDRAM at 0x{m.rdram_base:016X}")
    print()

    # Define regions to monitor
    # We scan the ENTIRE 4MB RDRAM in chunks
    # But for speed, focus on dynamic data areas
    regions = [
        (0x000000, 0x001000),   # Boot/header - shouldn't change
        (0x060000, 0x080000),   # Game data tables
        (0x080000, 0x0A0000),   # More game data
        (0x0A0000, 0x0C0000),   # More game data
        (0x0C0000, 0x100000),   # More game data
        (0x100000, 0x140000),   # Dynamic RAM area 1
        (0x140000, 0x180000),   # Dynamic RAM area 2
        (0x180000, 0x1C0000),   # Dynamic RAM area 3
        (0x1C0000, 0x200000),   # Dynamic RAM area 4
        (0x200000, 0x240000),   # Upper RAM 1
        (0x240000, 0x280000),   # Upper RAM 2
        (0x280000, 0x2C0000),   # Upper RAM 3 (graphics)
        (0x2C0000, 0x300000),   # Upper RAM 4 (graphics)
        (0x300000, 0x340000),   # Upper RAM 5
        (0x340000, 0x380000),   # Upper RAM 6
        (0x380000, 0x3C0000),   # Upper RAM 7
        (0x3C0000, 0x400000),   # Upper RAM 8
    ]

    print("Taking initial snapshot... (DO NOT move in the game yet)")
    snap1 = take_snapshot(m, regions)
    total_bytes = sum(len(d) for d in snap1.values())
    print(f"Snapshot taken: {total_bytes} bytes captured")
    
    print()
    print("=" * 60)
    print("NOW: Move the cursor in the game menu (e.g., from one")
    print("     option to the next). Then press Enter here.")
    print("=" * 60)
    input("Press Enter after moving the cursor...")
    print()

    print("Taking second snapshot...")
    snap2 = take_snapshot(m, regions)
    
    changes = diff_snapshots(snap1, snap2)
    print(f"Found {len(changes)} changed bytes")
    
    if not changes:
        print("No changes detected! Make sure you moved in the game.")
        m.disconnect()
        return
    
    groups = group_changes(changes)
    print(f"Grouped into {len(groups)} region(s)")
    print()

    # Categorize changes
    cursor_candidates = []
    small_changes = []
    large_changes = []
    
    for group in groups:
        if len(group) <= 4:
            for addr, old_val, new_val in group:
                delta = new_val - old_val
                # Potential cursor: small delta
                if abs(delta) <= 10 or delta in (255, 254, 253, -1, -2, -3):
                    cursor_candidates.append((addr, old_val, new_val, delta))
                else:
                    small_changes.append((addr, old_val, new_val, delta))
        elif len(group) <= 64:
            large_changes.append(group)
    
    print("=" * 60)
    print("POTENTIAL CURSOR/MENU STATE ADDRESSES (small delta)")
    print("=" * 60)
    for addr, old_val, new_val, delta in cursor_candidates:
        # Read context
        ctx = m.read_bytes(max(0, addr - 4), 16)
        ctx_hex = " ".join(f"{b:02X}" for b in ctx) if ctx else "?"
        print(f"  0x{addr:06X}: {old_val:3d} (0x{old_val:02X}) -> {new_val:3d} (0x{new_val:02X})  delta={delta:+d}")
        print(f"           Context: {ctx_hex}")
    
    if small_changes:
        print()
        print("=" * 60)
        print("OTHER SMALL CHANGES (1-4 bytes)")
        print("=" * 60)
        for addr, old_val, new_val, delta in small_changes[:30]:
            print(f"  0x{addr:06X}: 0x{old_val:02X} -> 0x{new_val:02X}  delta={delta:+d}")
    
    if large_changes:
        print()
        print("=" * 60)
        print(f"LARGER CHANGED REGIONS ({len(large_changes)} groups)")
        print("=" * 60)
        for group in large_changes[:20]:
            first = group[0][0]
            last = group[-1][0]
            print(f"  0x{first:06X} - 0x{last:06X} ({len(group)} bytes)")
    
    # Second differential
    print()
    print("=" * 60)
    print("Move the cursor AGAIN (same direction) and press Enter")
    print("to confirm which address tracks the cursor.")
    print("=" * 60)
    input("Press Enter after moving cursor again...")
    
    snap3 = take_snapshot(m, regions)
    changes2 = diff_snapshots(snap2, snap3)
    
    if changes2:
        # Find addresses that changed in BOTH diffs
        addrs1 = set(c[0] for c in changes)
        addrs2 = set(c[0] for c in changes2)
        consistent = addrs1 & addrs2
        
        if consistent:
            print(f"\nAddresses that changed BOTH times ({len(consistent)}):")
            for addr in sorted(consistent):
                # Get values from all 3 snapshots
                v1 = next((c[1] for c in changes if c[0] == addr), None)
                v2 = next((c[2] for c in changes if c[0] == addr), None)
                v3 = next((c[2] for c in changes2 if c[0] == addr), None)
                if v1 is not None and v2 is not None and v3 is not None:
                    d1 = v2 - v1
                    d2 = v3 - v2
                    marker = " <== CURSOR!" if d1 == d2 and abs(d1) <= 5 else ""
                    print(f"  0x{addr:06X}: {v1} -> {v2} -> {v3}  (delta: {d1:+d}, {d2:+d}){marker}")
        else:
            print("\nNo addresses changed in both diffs.")
            print("The cursor might use different addresses or a pointer-based system.")
    
    m.disconnect()
    print("\nDone!")


if __name__ == "__main__":
    main()
