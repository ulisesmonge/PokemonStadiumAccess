"""
Detailed look at the critical findings:
1. Text matches (BATTLE, STADIUM, etc.)
2. Character table at 0x073000
3. "comment" text region at 0x071E00
"""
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


def hex_dump_ws(data, base_addr):
    """Word-swapped hex dump with text."""
    lines = []
    for i in range(0, len(data), 16):
        chunk = data[i:i+16]
        # Un-wordswap
        unswapped = bytearray()
        for j in range(0, len(chunk), 4):
            grp = chunk[j:j+4]
            unswapped.extend(reversed(grp))
        
        hex_part = " ".join(f"{b:02X}" for b in unswapped)
        text_part = ""
        for b in unswapped:
            if 0x20 <= b <= 0x7E:
                text_part += chr(b)
            else:
                text_part += "."
        lines.append(f"  0x{base_addr+i:06X}: {hex_part:<48s} | {text_part}")
    return "\n".join(lines)


def main():
    m = MemoryReader()
    if not m.connect():
        print("Failed to connect!")
        return

    print("=" * 70)
    print("1. SEARCH RESULTS FOR MENU TEXT")
    print("=" * 70)

    search_terms = [
        b"BATTLE", b"STADIUM", b"GALLERY", b"FREE",
        b"POKEMON", b"RENTAL", b"CONTINUE",
        b"SELECT", b"PRESS", b"START", b"MENU",
        b"EVENT", b"KIDS", b"OAK",
    ]

    for term in search_terms:
        found = m.scan_for_string(term)
        if found:
            for addr in found:
                ctx = m.read_bytes(max(0, addr - 16), 80)
                ws = wordswap_text(ctx) if ctx else "N/A"
                print(f'  "{term.decode()}" at 0x{addr:06X}  ->  {ws[:80]}')

    print()
    print("=" * 70)
    print("2. CHARACTER TABLE REGION (0x073000)")
    print("   This looks like the font/character mapping!")
    print("=" * 70)
    
    data = m.read_bytes(0x073000, 512)
    if data:
        print(hex_dump_ws(data, 0x073000))

    print()
    print("=" * 70)
    print("3. 'COMMENT' REGION (0x071E00) - What is this?")
    print("=" * 70)
    
    data = m.read_bytes(0x071D00, 512)
    if data:
        print(hex_dump_ws(data, 0x071D00))

    print()
    print("=" * 70)
    print("4. MOVE/ITEM TABLE REGION (0x071000)")
    print("   This might be move names or game data tables")
    print("=" * 70)
    
    data = m.read_bytes(0x070F00, 768)
    if data:
        print(hex_dump_ws(data, 0x070F00))

    # New discovery: look for display list / framebuffer text
    # N64 games often have a "current screen state" variable
    print()
    print("=" * 70)
    print("5. SCANNING FOR GAME STATE / SCREEN ID")
    print("   Looking for small values (0-20) that might indicate menu screen")
    print("=" * 70)
    
    # The main menu has options: Gallery, Battle Now, etc.
    # Let's search for small state variables in typical game state regions
    # Usually in the first 64KB of game data
    for region_name, start, end in [
        ("Early game state", 0x000100, 0x001000),
        ("Low data", 0x001000, 0x010000),
        ("Mid data", 0x050000, 0x070000),
        ("Dynamic RAM", 0x100000, 0x120000),
    ]:
        data = m.read_bytes(start, min(end - start, 256))
        if data:
            ws = wordswap_text(data)
            print(f"\n  {region_name} (0x{start:06X}):")
            # Show first 64 bytes un-wordswapped as hex
            unswapped = bytearray()
            for i in range(0, min(64, len(data)), 4):
                chunk = data[i:i+4]
                unswapped.extend(reversed(chunk))
            hex_str = " ".join(f"{b:02X}" for b in unswapped)
            print(f"    {hex_str}")

    m.disconnect()
    print("\nDone.")


if __name__ == "__main__":
    main()
