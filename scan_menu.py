"""
Scan RDRAM for menu text strings while on the main menu.
Run this while Pokemon Stadium is on the Gallery/Battle screen.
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
    print("Scanning RDRAM for menu text...")
    print("=" * 70)

    search_terms = [
        b"GALLERY", b"Gallery", b"gallery",
        b"BATTLE", b"Battle", b"battle",
        b"FREE BATTLE", b"Free Battle",
        b"STADIUM", b"Stadium",
        b"KIDS CLUB", b"Kids Club",
        b"EVENT", b"Event",
        b"GYM LEADER", b"Gym Leader",
        b"GAME BOY", b"Game Boy",
        b"RENTAL", b"Rental",
        b"PROF", b"Prof",
        b"CHOOSE", b"Choose",
        b"SELECT", b"Select",
        b"OAK", b"Oak",
        b"PRESS", b"START",
        b"POKEMON", b"Pokemon",
        b"CONTINUE", b"Continue",
    ]

    found_any = False
    for term in search_terms:
        found = m.scan_for_string(term)
        if found:
            found_any = True
            for addr in found:
                # Read context around the match
                ctx_start = max(0, addr - 8)
                ctx = m.read_bytes(ctx_start, 64)
                if ctx:
                    ws_text = wordswap_text(ctx)
                    hex_preview = " ".join(f"{b:02X}" for b in ctx[:32])
                    print(f'  "{term.decode()}" at 0x{addr:06X}')
                    print(f"    Hex: {hex_preview}")
                    print(f"    WS text: {ws_text}")
                    print()

    if not found_any:
        print("No standard ASCII menu text found in RDRAM.")
        print()
        print("The game likely uses an indexed text system.")
        print("Let's try searching for the Pokemon name table and nearby data...")
        print()

    # Also do a broad scan for any readable ASCII text regions
    print("=" * 70)
    print("Scanning for readable ASCII text regions...")
    print("=" * 70)

    # Scan in 4KB chunks looking for regions with high ASCII content
    chunk_size = 4096
    rdram_size = 0x400000  # 4MB
    text_regions = []

    for offset in range(0, rdram_size, chunk_size):
        data = m.read_bytes(offset, chunk_size)
        if not data:
            continue

        # Un-wordswap
        unswapped = bytearray()
        for i in range(0, len(data), 4):
            chunk = data[i:i+4]
            unswapped.extend(reversed(chunk))

        # Count printable ASCII characters
        ascii_count = sum(1 for b in unswapped if 0x20 <= b <= 0x7E)
        ratio = ascii_count / chunk_size

        if ratio > 0.3:  # More than 30% ASCII = likely text region
            # Extract readable strings
            strings = []
            current = ""
            for b in unswapped:
                if 0x20 <= b <= 0x7E:
                    current += chr(b)
                else:
                    if len(current) >= 4:  # Only keep strings 4+ chars
                        strings.append(current)
                    current = ""
            if len(current) >= 4:
                strings.append(current)

            if strings:
                text_regions.append((offset, ratio, strings))
                print(f"\n  Region 0x{offset:06X} ({ratio*100:.0f}% ASCII):")
                for s in strings[:15]:  # Show first 15 strings
                    print(f"    -> \"{s}\"")
                if len(strings) > 15:
                    print(f"    ... and {len(strings)-15} more strings")

    print(f"\n\nTotal text-rich regions found: {len(text_regions)}")

    m.disconnect()
    print("\nDone.")


if __name__ == "__main__":
    main()
