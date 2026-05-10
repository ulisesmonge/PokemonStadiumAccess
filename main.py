"""
Pokemon Stadium Access - Main Script

Makes Pokemon Stadium (USA, N64) accessible to screen reader users
by reading the game's memory from Project64 and sending text to
the active screen reader (NVDA, JAWS, etc.).

Usage:
    1. Open Pokémon Stadium in Project64
    2. Run this script as Administrator:
       python main.py
    3. The script will connect to Project64 and start reading text

Commands:
    Press Ctrl+C to stop the script.
"""

import sys
import os
import time
import logging
import argparse

# Force UTF-8 console output on Windows to avoid encoding errors
if sys.platform == "win32":
    os.system("chcp 65001 > nul 2>&1")
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

import config
from memory_reader import MemoryReader
from screen_reader import ScreenReader
from game_state import GameState

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if config.DEBUG else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("stadium_access")


def run_exploration_mode(memory: MemoryReader, state: GameState, sr: ScreenReader):
    """
    Interactive exploration mode for discovering memory addresses.
    
    Includes tools to find cursor positions, menu state variables,
    and text buffers through memory diffing.
    """
    sr.speak("Exploration mode. Type commands to search memory.")
    
    # Snapshots for diff comparison
    snapshots = {}
    watch_addresses = {}  # addr -> (size, label)
    
    print("\n" + "=" * 60)
    print("POKEMON STADIUM ACCESS - MEMORY EXPLORATION MODE")
    print("=" * 60)
    print("\nCommands:")
    print("  search <text>      - Search RDRAM for a text string")
    print("  dump <addr> <size> - Dump memory region (hex)")
    print("  readws <addr> <size> - Read word-swapped text")
    print("  scan               - Scan for known game strings")
    print("  snapshot <name>    - Take memory snapshot")
    print("  diff <name>        - Compare current state vs snapshot")
    print("  watch <addr> <size> [label] - Add address to watch list")
    print("  watchlist          - Show all watched values")
    print("  monitor <addr> <size> - Monitor address for changes")
    print("  pokemon <offset>   - Read Pokemon name at name table offset")
    print("  quit               - Exit")
    print()
    
    def read_wordswapped(addr, size):
        """Read bytes and un-wordswap them (convert from PJ64 to N64 byte order)."""
        data = memory.read_bytes(addr, size)
        if not data:
            return None
        # Un-wordswap: reverse each 4-byte group
        result = bytearray()
        for i in range(0, len(data), 4):
            chunk = data[i:i+4]
            result.extend(reversed(chunk))
        return bytes(result)
    
    def wordswap_to_text(data):
        """Convert word-swapped bytes to readable ASCII text."""
        if not data:
            return ""
        unswapped = bytearray()
        for i in range(0, len(data), 4):
            chunk = data[i:i+4]
            unswapped.extend(reversed(chunk))
        # Decode as ASCII, stopping at null
        text = ""
        for b in unswapped:
            if b == 0:
                break
            if 0x20 <= b <= 0x7E:
                text += chr(b)
            else:
                text += "."
        return text
    
    while True:
        try:
            cmd = input("explore> ").strip()
            if not cmd:
                continue
            
            parts = cmd.split()
            command = parts[0].lower()
            
            if command == "quit" or command == "exit":
                break
            
            elif command == "search" and len(parts) >= 2:
                search_term = " ".join(parts[1:])
                print(f"\nSearching for '{search_term}' in RDRAM...")
                results = state.explore_memory_for_text(search_term)
                
                if results:
                    print(f"Found {len(results)} match(es):")
                    for r in results:
                        print(f"  Address: {r['hex_address']}")
                        print(f"  Context: {r['context_text']}")
                        print(f"  Hex:     {r['context_hex']}")
                        print()
                    sr.speak(f"Found {len(results)} matches for {search_term}")
                else:
                    print("No matches found.")
                    sr.speak(f"No matches found for {search_term}")
            
            elif command == "dump" and len(parts) >= 3:
                addr = int(parts[1], 16)
                size = int(parts[2], 0)
                dump = state.dump_memory_region(addr, size)
                if dump:
                    print(f"\nMemory dump at 0x{addr:08X} ({size} bytes):")
                    print(dump)
                else:
                    print("Failed to read memory.")
            
            elif command == "readws" and len(parts) >= 3:
                # Read and un-wordswap text
                addr = int(parts[1], 16)
                size = int(parts[2], 0)
                data = memory.read_bytes(addr, size)
                if data:
                    text = wordswap_to_text(data)
                    print(f"\nWord-swapped text at 0x{addr:08X}: '{text}'")
                    if text.strip():
                        sr.speak(text)
                else:
                    print("Failed to read memory.")
            
            elif command == "scan":
                print("\nScanning likely text regions...")
                from addresses import SEARCH_STRINGS
                for name, search_bytes in SEARCH_STRINGS.items():
                    found = memory.scan_for_string(search_bytes)
                    if found:
                        addrs = [f"0x{a:08X}" for a in found]
                        print(f"  '{name}': found at {', '.join(addrs)}")
                    else:
                        print(f"  '{name}': not found")
                print("\nScan complete.")
                sr.speak("Memory scan complete")
            
            elif command == "snapshot" and len(parts) >= 2:
                snap_name = parts[1]
                # Read small interesting regions instead of all 4MB
                # Focus on areas likely to contain game state
                regions = [
                    (0x000000, 0x001000, "boot/header"),
                    (0x060000, 0x080000, "data region 1"),
                    (0x080000, 0x0C0000, "data region 2"),
                    (0x0C0000, 0x100000, "data region 3"),
                    (0x100000, 0x200000, "mid RAM"),
                    (0x200000, 0x300000, "upper RAM 1"),
                    (0x300000, 0x400000, "upper RAM 2"),
                ]
                snapshot_data = {}
                for start, end, label in regions:
                    data = memory.read_bytes(start, end - start)
                    if data:
                        snapshot_data[(start, end)] = data
                
                snapshots[snap_name] = snapshot_data
                total = sum(len(d) for d in snapshot_data.values())
                print(f"\nSnapshot '{snap_name}' taken ({total} bytes)")
                sr.speak(f"Snapshot {snap_name} taken")
            
            elif command == "diff" and len(parts) >= 2:
                snap_name = parts[1]
                if snap_name not in snapshots:
                    print(f"Snapshot '{snap_name}' not found.")
                    print(f"Available: {', '.join(snapshots.keys()) or 'none'}")
                    continue
                
                print(f"\nComparing current state vs snapshot '{snap_name}'...")
                old_data = snapshots[snap_name]
                changes = []
                
                for (start, end), old_bytes in old_data.items():
                    new_bytes = memory.read_bytes(start, end - start)
                    if not new_bytes:
                        continue
                    
                    # Find changed bytes
                    for i in range(min(len(old_bytes), len(new_bytes))):
                        if old_bytes[i] != new_bytes[i]:
                            addr = start + i
                            changes.append((addr, old_bytes[i], new_bytes[i]))
                
                if changes:
                    # Group changes by proximity
                    groups = []
                    current_group = [changes[0]]
                    for c in changes[1:]:
                        if c[0] - current_group[-1][0] <= 16:
                            current_group.append(c)
                        else:
                            groups.append(current_group)
                            current_group = [c]
                    groups.append(current_group)
                    
                    print(f"Found {len(changes)} changed bytes in {len(groups)} region(s):\n")
                    
                    # Show most interesting changes (small value changes = likely counters/cursors)
                    cursor_candidates = []
                    for group in groups[:30]:  # Show up to 30 groups
                        first_addr = group[0][0]
                        last_addr = group[-1][0]
                        
                        if len(group) <= 8:
                            # Small change - likely a cursor or state variable
                            for addr, old_val, new_val in group:
                                delta = new_val - old_val
                                marker = " <-- CURSOR?" if abs(delta) in (1, 2, 255, 254) else ""
                                print(f"  0x{addr:08X}: {old_val:02X} -> {new_val:02X} (delta: {delta:+d}){marker}")
                                if abs(delta) in (1, 2, 255, 254):
                                    cursor_candidates.append(addr)
                        else:
                            print(f"  0x{first_addr:08X}-0x{last_addr:08X}: {len(group)} bytes changed")
                    
                    if cursor_candidates:
                        print(f"\n  Possible cursor/menu addresses: " +
                              ", ".join(f"0x{a:08X}" for a in cursor_candidates[:10]))
                        sr.speak(f"Found {len(cursor_candidates)} possible cursor addresses")
                    else:
                        sr.speak(f"Found {len(changes)} changed bytes")
                else:
                    print("No changes detected.")
                    sr.speak("No changes detected")
            
            elif command == "watch" and len(parts) >= 3:
                addr = int(parts[1], 16)
                size = int(parts[2], 0)
                label = parts[3] if len(parts) > 3 else f"addr_{addr:08X}"
                watch_addresses[addr] = (size, label)
                print(f"Watching 0x{addr:08X} ({size} bytes) as '{label}'")
            
            elif command == "watchlist":
                if not watch_addresses:
                    print("No watched addresses.")
                    continue
                print("\nWatched values:")
                for addr, (size, label) in sorted(watch_addresses.items()):
                    data = memory.read_bytes(addr, size)
                    if data:
                        hex_str = " ".join(f"{b:02X}" for b in data)
                        # Also show as integer if small
                        if size <= 4:
                            import struct
                            val = int.from_bytes(data, 'little')
                            print(f"  [{label}] 0x{addr:08X}: {hex_str} (={val})")
                        else:
                            ws_text = wordswap_to_text(data)
                            print(f"  [{label}] 0x{addr:08X}: {hex_str} ws='{ws_text}'")
                    else:
                        print(f"  [{label}] 0x{addr:08X}: READ ERROR")
            
            elif command == "pokemon" and len(parts) >= 2:
                # Read a Pokemon name from the name table
                # Name table starts at 0x6F7D0, entries ~20 bytes apart
                offset = int(parts[1], 0)
                name_addr = 0x6F7E0 + (offset * 0x1C)  # ~28 bytes per entry
                data = memory.read_bytes(name_addr, 20)
                if data:
                    name = wordswap_to_text(data)
                    print(f"Pokemon #{offset}: '{name}' (at 0x{name_addr:08X})")
                    sr.speak(name)
                else:
                    print("Failed to read.")
            
            elif command == "monitor" and len(parts) >= 3:
                addr = int(parts[1], 16)
                size = int(parts[2], 0)
                print(f"\nMonitoring 0x{addr:08X} ({size} bytes). Ctrl+C to stop.\n")
                
                last_data = None
                try:
                    while True:
                        data = memory.read_bytes(addr, size)
                        if data and data != last_data:
                            if size <= 4:
                                val = int.from_bytes(data, 'little')
                                hex_str = " ".join(f"{b:02X}" for b in data)
                                print(f"  [CHANGED] {hex_str} (={val})")
                            else:
                                ws_text = wordswap_to_text(data)
                                hex_str = " ".join(f"{b:02X}" for b in data[:16])
                                print(f"  [CHANGED] {hex_str}...  ws='{ws_text}'")
                            last_data = data
                        time.sleep(config.TEXT_POLL_INTERVAL)
                except KeyboardInterrupt:
                    print("\nMonitoring stopped.")
            
            elif command == "help":
                print("\nCommands:")
                print("  search <text>      - Search for ASCII text (tries word-swap too)")
                print("  dump <addr> <size> - Raw hex dump")
                print("  readws <addr> <size> - Read text (un-wordswapping)")
                print("  scan               - Scan for known game strings")
                print("  snapshot <name>    - Save memory state")
                print("  diff <name>        - Find what changed since snapshot")
                print("  watch <addr> <size> [label] - Add to watch list")
                print("  watchlist          - Show watched values")
                print("  monitor <addr> <size> - Live monitor for changes")
                print("  pokemon <number>   - Read Pokemon name by index")
                print("  quit               - Exit")
            
            else:
                print(f"Unknown command: {cmd}")
                print("Type 'help' for available commands")
        
        except KeyboardInterrupt:
            print("\n")
            break
        except ValueError as e:
            print(f"Invalid input: {e}")
        except Exception as e:
            print(f"Error: {e}")


def run_access_mode(memory: MemoryReader, state: GameState, sr: ScreenReader):
    """
    Main accessibility mode — continuously monitors the game
    and reads text through the screen reader.
    """
    sr.speak("Pokémon Stadium Access is active. Playing game text through screen reader.")
    
    logger.info("Starting accessibility monitoring loop...")
    logger.info(f"Text poll interval: {config.TEXT_POLL_INTERVAL}s")
    
    try:
        while True:
            # Check connection
            if not memory.is_connected():
                sr.speak("Lost connection to Project64. Attempting to reconnect...")
                if not memory.connect():
                    sr.speak("Could not reconnect. Exiting.")
                    break
                sr.speak("Reconnected to Project64.")
            
            # Update game state
            state.update()
            
            # Check for text changes
            new_text = state.get_text_if_changed()
            if new_text:
                sr.speak(new_text, interrupt=config.INTERRUPT_SPEECH)
            
            time.sleep(config.TEXT_POLL_INTERVAL)
    
    except KeyboardInterrupt:
        print("\n")
        sr.speak("Pokémon Stadium Access stopped.")
        logger.info("Stopped by user.")


def main():
    parser = argparse.ArgumentParser(
        description="Pokémon Stadium Access — Screen Reader Integration"
    )
    parser.add_argument(
        "--explore", "-e",
        action="store_true",
        help="Run in exploration mode to discover memory addresses"
    )
    parser.add_argument(
        "--debug", "-d",
        action="store_true", 
        help="Enable debug logging"
    )
    args = parser.parse_args()
    
    if args.debug:
        config.DEBUG = True
        logging.getLogger().setLevel(logging.DEBUG)
    
    print("=" * 60)
    print("  POKEMON STADIUM ACCESS")
    print("  Screen Reader Integration for Project64")
    print("=" * 60)
    print()
    
    # Initialize screen reader
    sr = ScreenReader()
    sr_ok = sr.initialize()
    if sr_ok:
        print("[OK] Screen reader detected and active")
    else:
        print("[!!] No screen reader detected - using console output")
    
    # Connect to Project64
    print(f"\nConnecting to {config.PROCESS_NAME}...")
    memory = MemoryReader()
    if not memory.connect():
        sr.speak("Could not connect to Project 64. Make sure it's running and try with administrator privileges.")
        print("\n[FAIL] Failed to connect to Project64")
        print("  Make sure:")
        print("  1. Project64 is running with a game loaded")
        print("  2. This script is run as Administrator")
        print("  3. The process name in config.py is correct")
        sr.shutdown()
        sys.exit(1)
    
    print(f"[OK] Connected to Project64 (RDRAM at 0x{memory.rdram_base:016X})")
    
    # Verify we can read the ROM
    rom_title = memory.read_bytes(0x20, 20)
    if rom_title:
        title = rom_title.decode('ascii', errors='ignore').strip('\x00').strip()
        print(f"[OK] ROM detected: {title}")
        sr.speak(f"Connected. ROM: {title}")
    else:
        print("[!!] Could not read ROM title (game may not be loaded yet)")
        sr.speak("Connected to Project 64 but could not read ROM. Load a game first.")
    
    # Create game state tracker
    state = GameState(memory)
    
    # Run appropriate mode
    try:
        if args.explore:
            run_exploration_mode(memory, state, sr)
        else:
            run_access_mode(memory, state, sr)
    finally:
        memory.disconnect()
        sr.shutdown()
        print("\nPokemon Stadium Access shut down.")


if __name__ == "__main__":
    main()
