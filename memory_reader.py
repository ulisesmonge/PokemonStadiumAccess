"""
Memory Reader Module for Pokémon Stadium Access.

Handles connecting to the Project64 process and reading N64 RDRAM
from the emulator's process memory space.
"""

import ctypes
import ctypes.wintypes
import re
import struct
import logging
from typing import Optional

import pymem
import pymem.process

import config

logger = logging.getLogger(__name__)

# Windows API constants for VirtualQueryEx
MEM_COMMIT = 0x1000
MEM_PRIVATE = 0x20000
PAGE_READWRITE = 0x04
PAGE_EXECUTE_READWRITE = 0x40


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    """Windows MEMORY_BASIC_INFORMATION structure for VirtualQueryEx."""
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", ctypes.wintypes.DWORD),
        ("RegionSize", ctypes.c_size_t),
        ("State", ctypes.wintypes.DWORD),
        ("Protect", ctypes.wintypes.DWORD),
        ("Type", ctypes.wintypes.DWORD),
    ]


class MemoryReader:
    """
    Reads N64 RDRAM from the Project64 emulator process.
    
    Project64 maps the N64's RDRAM into its own process memory.
    We need to:
    1. Find the Project64 process
    2. Locate where RDRAM is mapped in the process
    3. Read bytes from specific N64 addresses by adding them to the RDRAM base
    """
    
    # Byte-order variants of the N64 ROM header signature (0x80371240)
    # Project64 may store RDRAM in different byte orders depending on internal format
    ROM_SIGNATURES = [
        (b"\x80\x37\x12\x40", "big-endian (z64)"),       # .z64 format
        (b"\x40\x12\x37\x80", "little-endian (n64)"),     # .n64 format (word-swapped)
        (b"\x37\x80\x40\x12", "byte-swapped (v64)"),      # .v64 format
    ]
    
    def __init__(self):
        self.pm: Optional[pymem.Pymem] = None
        self.rdram_base: Optional[int] = None
        self.byte_order: Optional[str] = None  # Track which byte order RDRAM uses
        self.connected = False
    
    def connect(self) -> bool:
        """
        Connect to the Project64 process and locate RDRAM.
        
        Returns:
            True if connection was successful
        """
        try:
            logger.info(f"Searching for process: {config.PROCESS_NAME}")
            self.pm = pymem.Pymem(config.PROCESS_NAME)
            logger.info(f"Connected to Project64 (PID: {self.pm.process_id})")
            
            # Now find the RDRAM base address
            self.rdram_base = self._find_rdram_base()
            if self.rdram_base:
                logger.info(f"RDRAM base found at: 0x{self.rdram_base:016X}")
                self.connected = True
                return True
            else:
                logger.error("Could not locate RDRAM in Project64's memory.")
                return False
                
        except pymem.exception.ProcessNotFound:
            logger.error(
                f"Process '{config.PROCESS_NAME}' not found. "
                "Make sure Project64 is running."
            )
            return False
        except pymem.exception.CouldNotOpenProcess:
            logger.error(
                "Could not open Project64 process. "
                "Try running this script as Administrator."
            )
            return False
        except Exception as e:
            logger.error(f"Unexpected error connecting to Project64: {e}")
            return False
    
    def _find_rdram_base(self) -> Optional[int]:
        """
        Find the base address of N64 RDRAM within Project64's process memory.
        
        Uses multiple strategies in order:
        0. Try the Fixed RDRAM Address (0x20000000) - requires Project64.cfg setting
        1. Enumerate memory regions to find large (4MB/8MB) R/W blocks
        2. Validate candidates by searching for ROM header signatures
        3. Search for known game strings as fallback
        """
        if not self.pm:
            return None
        
        logger.info("Scanning for RDRAM base address...")
        
        # Strategy 0: Try the Fixed RDRAM Address
        # This is the most reliable method. Requires adding to Project64.cfg:
        #   Fixed Rdram Address=536870912
        # This puts RDRAM at 0x20000000
        fixed_addr = config.FIXED_RDRAM_ADDRESS
        if fixed_addr:
            logger.info(f"Trying Fixed RDRAM Address: 0x{fixed_addr:08X}")
            try:
                test_data = self.pm.read_bytes(fixed_addr, 4)
                if test_data:
                    # Check if this looks like a valid ROM header
                    for sig, order_name in self.ROM_SIGNATURES:
                        if test_data == sig:
                            logger.info(f"Fixed RDRAM confirmed! ROM header ({order_name})")
                            self.byte_order = order_name
                            return fixed_addr
                    
                    # Even without ROM header, if we can read the address,
                    # the fixed address is likely correct
                    logger.info(f"Fixed RDRAM address is readable (first 4 bytes: {test_data.hex()})")
                    
                    # Verify by reading more data and looking for N64 patterns
                    header = self.pm.read_bytes(fixed_addr, 64)
                    title = self._read_rom_title(header, "big-endian")
                    if title and any(c.isalpha() for c in title):
                        logger.info(f"ROM title at fixed address: '{title}'")
                        self.byte_order = "big-endian"
                    else:
                        # Try other byte orders for the title
                        for _, order_name in self.ROM_SIGNATURES:
                            title = self._read_rom_title(header, order_name)
                            if title and any(c.isalpha() for c in title):
                                logger.info(f"ROM title ({order_name}): '{title}'")
                                self.byte_order = order_name
                                break
                    
                    return fixed_addr
                    
            except Exception as e:
                logger.debug(f"Fixed address 0x{fixed_addr:08X} not accessible: {e}")
        
        # Strategy 1: Find large R/W memory regions (RDRAM is 4MB or 8MB)
        candidates = self._find_large_rw_regions()
        
        if candidates:
            logger.info(f"Found {len(candidates)} candidate memory region(s)")
            
            # Check each candidate for ROM header signatures
            for base_addr, region_size in candidates:
                logger.debug(
                    f"Checking region at 0x{base_addr:016X} "
                    f"(size: {region_size / 1024 / 1024:.1f} MB)"
                )
                result = self._validate_rdram_region(base_addr, region_size)
                if result:
                    return result
        
        # Strategy 2: Search entire process memory for known game strings
        logger.info("No valid RDRAM in large regions, searching for game strings...")
        result = self._find_rdram_by_game_strings()
        if result:
            return result
        
        # Strategy 3: Try ALL R/W regions, not just large ones
        logger.info("Trying all committed R/W regions...")
        all_regions = self._find_large_rw_regions(min_size=0x100000)  # 1MB+
        for base_addr, region_size in all_regions:
            result = self._validate_rdram_region(base_addr, region_size)
            if result:
                return result
        
        logger.error(
            "Could not find RDRAM base address. "
            "Make sure a game is loaded in Project64."
        )
        return None
    
    def _find_large_rw_regions(self, min_size: int = 0x400000) -> list[tuple[int, int]]:
        """
        Enumerate virtual memory regions and find large committed R/W blocks.
        
        RDRAM is allocated by Project64 as a VirtualAlloc'd region of 4MB or 8MB.
        We look for private, committed, read-write regions of the right size.
        
        Args:
            min_size: Minimum region size to consider (default 4MB)
            
        Returns:
            List of (base_address, size) tuples, sorted by size descending
        """
        results = []
        kernel32 = ctypes.windll.kernel32
        
        address = 0
        mbi = MEMORY_BASIC_INFORMATION()
        mbi_size = ctypes.sizeof(mbi)
        
        # Collect module address ranges to exclude them
        module_ranges = []
        try:
            modules = list(pymem.process.enum_process_module(self.pm.process_handle))
            for module in modules:
                mod_base = module.lpBaseOfDll
                mod_size = module.SizeOfImage
                module_ranges.append((mod_base, mod_base + mod_size))
                logger.debug(f"Module: {module.name} at 0x{mod_base:016X} size={mod_size}")
        except Exception as e:
            logger.debug(f"Module enumeration error: {e}")
        
        # Scan all memory regions
        while True:
            result = kernel32.VirtualQueryEx(
                self.pm.process_handle,
                ctypes.c_void_p(address),
                ctypes.byref(mbi),
                mbi_size,
            )
            if result == 0:
                break
            
            # Check if this is a committed, private, read-write region
            if (mbi.State == MEM_COMMIT and 
                mbi.RegionSize >= min_size and
                mbi.Protect in (PAGE_READWRITE, PAGE_EXECUTE_READWRITE)):
                
                base = mbi.BaseAddress if mbi.BaseAddress else address
                size = mbi.RegionSize
                
                # Skip regions that are within known modules (DLLs, EXE)
                in_module = False
                for mod_start, mod_end in module_ranges:
                    if mod_start <= base < mod_end:
                        in_module = True
                        break
                
                if not in_module:
                    results.append((base, size))
                    logger.debug(
                        f"Candidate R/W region: 0x{base:016X} "
                        f"size={size} ({size/1024/1024:.1f}MB)"
                    )
            
            # Move to next region
            address = (mbi.BaseAddress if mbi.BaseAddress else address) + mbi.RegionSize
            if address <= 0:
                break
        
        # Sort by size (largest first — RDRAM is likely one of the largest)
        results.sort(key=lambda x: x[1], reverse=True)
        return results
    
    def _validate_rdram_region(self, base_addr: int, region_size: int) -> Optional[int]:
        """
        Check if a memory region contains valid N64 RDRAM by looking for
        ROM header signatures at the start.
        
        Args:
            base_addr: Base address of the memory region
            region_size: Size of the region
            
        Returns:
            Base address if valid RDRAM, None otherwise
        """
        try:
            # Read the first 64 bytes of the region
            header = self.pm.read_bytes(base_addr, 64)
            first_4 = header[:4]
            
            # Check all possible byte orders for the ROM signature
            for sig, order_name in self.ROM_SIGNATURES:
                if first_4 == sig:
                    logger.info(f"ROM header signature found ({order_name}) at 0x{base_addr:016X}")
                    self.byte_order = order_name
                    
                    # Try to read the game title to confirm
                    title = self._read_rom_title(header, order_name)
                    if title:
                        logger.info(f"ROM title: '{title}'")
                    return base_addr
            
            # Even without the header at offset 0, check if this region has
            # game data. Scan the ENTIRE region for known game strings.
            # We read in chunks to avoid memory issues with very large regions.
            chunk_size = min(region_size, 0x400000)  # Read in 4MB chunks
            
            # Search strings — use multiple variants
            # N64 is big-endian, but emulators may store in host (little-endian) order
            # with various byte-swapping schemes
            search_strings_plain = [
                b"Pokemon Stadium", b"POKEMON STADIUM",
                b"BATTLE", b"PIKACHU", b"CHARIZARD",
                b"BULBASAUR", b"MEWTWO", b"BLASTOISE",
            ]
            
            for offset in range(0, region_size, chunk_size):
                read_size = min(chunk_size, region_size - offset)
                try:
                    chunk = self.pm.read_bytes(base_addr + offset, read_size)
                except Exception:
                    continue
                
                if not chunk:
                    continue
                
                for search_str in search_strings_plain:
                    # Plain ASCII search
                    if search_str in chunk:
                        found_at = chunk.find(search_str)
                        abs_addr = base_addr + offset + found_at
                        logger.info(
                            f"Found '{search_str.decode()}' at 0x{abs_addr:016X} "
                            f"in region at 0x{base_addr:016X}"
                        )
                        self.byte_order = "big-endian"
                        return base_addr
                    
                    # Byte-swapped (swap every pair of bytes)
                    swapped2 = self._byteswap_string(search_str)
                    if swapped2 in chunk:
                        found_at = chunk.find(swapped2)
                        abs_addr = base_addr + offset + found_at
                        logger.info(
                            f"Found '{search_str.decode()}' (byte-swapped) at "
                            f"0x{abs_addr:016X} in region at 0x{base_addr:016X}"
                        )
                        self.byte_order = "byte-swapped"
                        return base_addr
                    
                    # Word-swapped (swap every 4 bytes — common in N64 emulators)
                    swapped4 = self._wordswap_string(search_str)
                    if swapped4 in chunk:
                        found_at = chunk.find(swapped4)
                        abs_addr = base_addr + offset + found_at
                        logger.info(
                            f"Found '{search_str.decode()}' (word-swapped) at "
                            f"0x{abs_addr:016X} in region at 0x{base_addr:016X}"
                        )
                        self.byte_order = "word-swapped"
                        return base_addr
            
        except Exception as e:
            logger.debug(f"Error checking region at 0x{base_addr:016X}: {e}")
        
        return None
    
    def _find_rdram_by_game_strings(self) -> Optional[int]:
        """
        Search entire process memory for known Pokémon Stadium strings
        to locate RDRAM.
        """
        # Strings that should exist in memory when the game is running
        search_strings = [
            b"Pokemon Stadium",
            b"POKEMON STADIUM",
        ]
        
        for search_str in search_strings:
            try:
                regex_pattern = re.escape(search_str)
                found = pymem.pattern.pattern_scan_all(
                    self.pm.process_handle,
                    regex_pattern,
                    return_multiple=True,
                )
                if found:
                    for addr in found:
                        logger.info(
                            f"Found '{search_str.decode()}' at 0x{addr:016X}"
                        )
                        # The ROM title is at offset 0x20 in the ROM header
                        # So RDRAM base should be addr - 0x20
                        potential_base = addr - 0x20
                        
                        # Verify by reading what should be the ROM header
                        try:
                            header = self.pm.read_bytes(potential_base, 4)
                            for sig, order_name in self.ROM_SIGNATURES:
                                if header == sig:
                                    logger.info(
                                        f"Confirmed RDRAM at 0x{potential_base:016X} "
                                        f"({order_name})"
                                    )
                                    self.byte_order = order_name
                                    return potential_base
                        except Exception:
                            pass
                        
                        # Even without header match, if we found game text,
                        # the RDRAM base is likely page-aligned near this address
                        page_aligned = potential_base & ~0xFFFF  # Align to 64KB
                        logger.info(
                            f"Using page-aligned base: 0x{page_aligned:016X}"
                        )
                        self.byte_order = "unknown"
                        return page_aligned
                        
            except Exception as e:
                logger.debug(f"String search for '{search_str.decode()}' failed: {e}")
        
        return None
    
    def _read_rom_title(self, header: bytes, byte_order: str) -> Optional[str]:
        """Extract the ROM title from a 64-byte header, handling byte order."""
        try:
            title_bytes = header[0x20:0x34]
            
            if "little-endian" in byte_order or "n64" in byte_order:
                # Word-swap: swap every 4 bytes
                swapped = bytearray()
                for i in range(0, len(title_bytes), 4):
                    chunk = title_bytes[i:i+4]
                    swapped.extend(reversed(chunk))
                title_bytes = bytes(swapped)
            elif "byte-swapped" in byte_order or "v64" in byte_order:
                # Byte-swap: swap every 2 bytes
                swapped = bytearray()
                for i in range(0, len(title_bytes), 2):
                    swapped.append(title_bytes[i+1] if i+1 < len(title_bytes) else 0)
                    swapped.append(title_bytes[i])
                title_bytes = bytes(swapped)
            
            title = title_bytes.decode('ascii', errors='ignore').strip('\x00').strip()
            return title if title else None
        except Exception:
            return None
    
    @staticmethod
    def _byteswap_string(s: bytes) -> bytes:
        """Swap every pair of bytes in a byte string (v64 format)."""
        result = bytearray()
        for i in range(0, len(s) - 1, 2):
            result.append(s[i+1])
            result.append(s[i])
        if len(s) % 2:
            result.append(s[-1])
        return bytes(result)
    
    @staticmethod
    def _wordswap_string(s: bytes) -> bytes:
        """Reverse every 4-byte word in a byte string (n64/little-endian format).
        
        In word-swapped format, "ABCD" becomes "DCBA" within each 4-byte group.
        This is common in N64 emulators that store RDRAM in host byte order.
        """
        # Pad to multiple of 4
        padded = s + b'\x00' * ((4 - len(s) % 4) % 4)
        result = bytearray()
        for i in range(0, len(padded), 4):
            word = padded[i:i+4]
            result.extend(reversed(word))
        return bytes(result[:len(s)])
    
    def read_byte(self, n64_addr: int) -> Optional[int]:
        """
        Read a single byte from N64 address space.
        
        Args:
            n64_addr: N64 RDRAM offset (0x00000000 - 0x003FFFFF for 4MB)
                      or virtual address (0x80000000+)
        
        Returns:
            Byte value (0-255) or None if read failed
        """
        return self._read_value(n64_addr, 1, "B")
    
    def read_u16(self, n64_addr: int) -> Optional[int]:
        """
        Read a 16-bit unsigned integer (big-endian, as N64 is big-endian).
        
        Args:
            n64_addr: N64 address
            
        Returns:
            16-bit value or None
        """
        data = self.read_bytes(n64_addr, 2)
        if data and len(data) == 2:
            return struct.unpack(">H", data)[0]  # Big-endian
        return None
    
    def read_u32(self, n64_addr: int) -> Optional[int]:
        """
        Read a 32-bit unsigned integer (big-endian).
        
        Args:
            n64_addr: N64 address
            
        Returns:
            32-bit value or None
        """
        data = self.read_bytes(n64_addr, 4)
        if data and len(data) == 4:
            return struct.unpack(">I", data)[0]  # Big-endian
        return None
    
    def read_bytes(self, n64_addr: int, size: int) -> Optional[bytes]:
        """
        Read a block of bytes from N64 address space.
        
        Args:
            n64_addr: N64 address (RDRAM offset or virtual 0x80xxxxxx)
            size: Number of bytes to read
            
        Returns:
            bytes object or None if read failed
        """
        if not self.connected or not self.pm or self.rdram_base is None:
            return None
        
        # Convert N64 virtual address to RDRAM offset if needed
        offset = self._n64_to_offset(n64_addr)
        if offset is None or offset < 0 or offset + size > config.RDRAM_SIZE:
            return None
        
        try:
            # Calculate the actual process memory address
            process_addr = self.rdram_base + offset
            return self.pm.read_bytes(process_addr, size)
        except Exception as e:
            logger.debug(f"Error reading {size} bytes at N64 addr 0x{n64_addr:08X}: {e}")
            return None
    
    def _read_value(self, n64_addr: int, size: int, fmt: str) -> Optional[int]:
        """Read a value of given size using struct format."""
        data = self.read_bytes(n64_addr, size)
        if data and len(data) == size:
            return struct.unpack(fmt, data)[0]
        return None
    
    @staticmethod
    def _n64_to_offset(addr: int) -> Optional[int]:
        """
        Convert an N64 address to an RDRAM offset.
        
        N64 memory map:
        - 0x80000000-0x803FFFFF: RDRAM (cached, KSEG0)
        - 0xA0000000-0xA03FFFFF: RDRAM (uncached, KSEG1)
        - 0x00000000-0x003FFFFF: RDRAM offset (what we use)
        
        Args:
            addr: N64 address (offset, KSEG0, or KSEG1)
            
        Returns:
            RDRAM offset (0x00000000-0x003FFFFF)
        """
        if addr >= 0xA0000000:
            return addr - 0xA0000000  # KSEG1 (uncached)
        elif addr >= 0x80000000:
            return addr - 0x80000000  # KSEG0 (cached)
        else:
            return addr  # Already an offset
    
    def scan_for_string(self, search_bytes: bytes, 
                         start: int = 0, end: int = 0) -> list[int]:
        """
        Scan RDRAM for a specific byte sequence.
        Searches for both plain and word-swapped variants since
        Project64 stores RDRAM in host (little-endian) byte order.
        
        Args:
            search_bytes: Bytes to search for
            start: Start offset in RDRAM
            end: End offset in RDRAM (0 = full RDRAM)
            
        Returns:
            List of RDRAM offsets where the string was found
        """
        if not self.connected:
            return []
        
        if end == 0:
            end = config.RDRAM_SIZE
        
        results = []
        chunk_size = 0x100000  # Read 1MB at a time
        search_len = len(search_bytes)
        
        # Also generate word-swapped version for searching
        swapped = self._wordswap_string(search_bytes)
        
        for chunk_start in range(start, end, chunk_size):
            read_size = min(chunk_size + search_len, end - chunk_start)
            data = self.read_bytes(chunk_start, read_size)
            if not data:
                continue
            
            # Search for plain version
            pos = 0
            while True:
                pos = data.find(search_bytes, pos)
                if pos == -1:
                    break
                results.append(chunk_start + pos)
                pos += search_len
            
            # Search for word-swapped version
            pos = 0
            while True:
                pos = data.find(swapped, pos)
                if pos == -1:
                    break
                results.append(chunk_start + pos)
                pos += search_len
        
        return results
    
    def disconnect(self):
        """Disconnect from Project64."""
        if self.pm:
            try:
                self.pm.close_process()
            except Exception:
                pass
        self.pm = None
        self.rdram_base = None
        self.connected = False
        logger.info("Disconnected from Project64")
    
    def is_connected(self) -> bool:
        """Check if we're still connected to Project64."""
        if not self.connected or not self.pm:
            return False
        try:
            # Try to read a small amount of data to verify connection
            self.pm.read_bytes(self.rdram_base, 1)
            return True
        except Exception:
            self.connected = False
            return False
