"""
Focused scan: Search for menu text in RDRAM.
Only shows the initial text matches, not the broad ASCII scan.
"""
from memory_reader import MemoryReader


def wordswap_text(data):
    """Un-wordswap bytes and convert to text."""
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
            text += "?"
    return text


def main():
    m = MemoryReader()
    if not m.connect():
        print("Failed to connect to Project64!")
        return

    print(f"Connected. RDRAM at 0x{m.rdram_base:016X}")
    print("=" * 70)

    search_terms = [
        b"GALLERY", b"Gallery", b"gallery",
        b"BATTLE", b"Battle", b"battle",
        b"FREE BATTLE", b"Free Battle",
        b"STADIUM", b"Stadium", b"stadium",
        b"KIDS CLUB", b"Kids Club",
        b"EVENT", b"Event",
        b"GYM LEADER", b"Gym Leader",
        b"GAME BOY", b"Game Boy",
        b"RENTAL", b"Rental",
        b"PROF", b"Prof",
        b"CHOOSE", b"Choose",
        b"SELECT", b"Select",
        b"OAK", b"PRESS", b"START",
        b"POKEMON", b"Pokemon",
        b"CONTINUE", b"Continue",
        b"PLAY", b"MENU", b"OPTION",
        b"CANCEL", b"YES", b"EXIT",
    ]

    found_count = 0
    for term in search_terms:
        found = m.scan_for_string(term)
        if found:
            for addr in found:
                found_count += 1
                ctx_start = max(0, addr - 8)
                ctx = m.read_bytes(ctx_start, 64)
                if ctx:
                    ws_text = wordswap_text(ctx)
                    hex_preview = " ".join(f"{b:02X}" for b in ctx[:32])
                    print(f'  [{found_count}] "{term.decode()}" at 0x{addr:06X}')
                    print(f"    WS text: {ws_text}")
                    print()

    print(f"\nTotal matches: {found_count}")

    # Now let's look specifically at the Pokemon name table area
    # and nearby structures for menu-related text
    print("\n" + "=" * 70)
    print("Checking known name table region (0x6F000 - 0x75000)...")
    print("=" * 70)
    
    for offset in range(0x6F000, 0x75000, 256):
        data = m.read_bytes(offset, 256)
        if not data:
            continue
        ws = wordswap_text(data)
        # Only show if it has readable words
        words = []
        current = ""
        for c in ws:
            if c != "." and c != "?":
                current += c
            else:
                if len(current) >= 3:
                    words.append(current)
                current = ""
        if len(current) >= 3:
            words.append(current)
        
        if words and any(len(w) >= 5 for w in words):
            print(f"\n  0x{offset:06X}: {' | '.join(words[:20])}")

    # Search for Japanese/custom encoding text
    # Pokemon Stadium might use custom tile indices for text rendering
    print("\n" + "=" * 70)
    print("Searching for potential text table pointers...")
    print("=" * 70)
    
    # Look for pointer-like values that point near the name table
    import struct
    for offset in range(0, 0x400000, 4):
        data = m.read_bytes(offset, 4)
        if not data or len(data) < 4:
            continue
        # Read as big-endian (un-wordswapped)
        val = struct.unpack("<I", data)[0]  # Little-endian because word-swapped
        # Check if it points to 0x8006F000-0x80075000 (name table region)
        if 0x8006F000 <= val <= 0x80075000:
            if offset < 0x6F000 or offset > 0x75000:  # Skip self-references
                # Only print the first 50
                if found_count < 50:
                    found_count += 1
                    print(f"  Pointer at 0x{offset:06X} -> 0x{val:08X}")
    
    m.disconnect()
    print("\nDone.")


if __name__ == "__main__":
    main()
