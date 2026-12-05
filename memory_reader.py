"""
Attach to Project64 and read the N64's RDRAM out of its process memory.

No emulator configuration is needed. The loaded ROM image is found in
the emulator's memory (or on disk, next to where Project64 keeps its
games); the game's boot code from that ROM is then searched for in the
process, which pins down where RDRAM lives.

Only plain Windows API calls are used (ctypes), opening the process
with read-only rights, so no administrator prompt is needed unless
Project64 itself runs elevated.
"""

import ctypes
import logging
import os
import re
import sys
from ctypes import wintypes
from typing import Iterator, Optional

import config
import text

logger = logging.getLogger(__name__)

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
TH32CS_SNAPPROCESS = 0x2
MEM_COMMIT = 0x1000
PAGE_NOACCESS = 0x01
PAGE_GUARD = 0x100

BOOT_CODE_ROM = 0x1000      # game code starts here in every N64 ROM
OS_MEM_SIZE = 0x318         # osMemSize, set by the boot code
_ROM_MAGICS = (b"\x80\x37\x12\x40", b"\x40\x12\x37\x80", b"\x37\x80\x40\x12")


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260),
    ]


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", wintypes.DWORD), ("RegionSize", ctypes.c_size_t),
        ("State", wintypes.DWORD), ("Protect", wintypes.DWORD),
        ("Type", wintypes.DWORD),
    ]


_k32.OpenProcess.restype = wintypes.HANDLE
_k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
_k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
_k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
_k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_k32.ReadProcessMemory.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t)]
_k32.VirtualQueryEx.restype = ctypes.c_size_t
_k32.VirtualQueryEx.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, ctypes.POINTER(MEMORY_BASIC_INFORMATION),
    ctypes.c_size_t]
_k32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
_k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]


def _find_pid(name: str) -> Optional[int]:
    snap = _k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == wintypes.HANDLE(-1).value:
        return None
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = _k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() == name.lower():
                return entry.th32ProcessID
            ok = _k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        _k32.CloseHandle(snap)
    return None


def _swap_words(data: bytes) -> bytes:
    """N64 byte order <-> the host order Project64 keeps RDRAM in."""
    out = bytearray(len(data))
    for i in range(4):
        out[i::4] = data[3 - i::4]
    return bytes(out)


class MemoryReader:
    def __init__(self) -> None:
        self.pid: Optional[int] = None
        self.rdram_base: Optional[int] = None
        self.rom: Optional[bytes] = None     # loaded ROM, big-endian order
        self.error = ""                      # why connect() failed
        self._handle = None

    # -- process ------------------------------------------------------------

    def connect(self) -> bool:
        self.pid = _find_pid(config.PROCESS_NAME)
        if self.pid is None:
            self.error = "Project64 is not running."
            return False
        self._handle = _k32.OpenProcess(
            PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, self.pid)
        if not self._handle:
            self.error = ("Could not open Project64. If it runs as "
                          "administrator, run this program as administrator too.")
            return False
        self.rom = self._rom_from_memory() or self._rom_from_disk()
        if self.rom is None:
            self.error = "No game is loaded in Project64."
            return False
        self.rdram_base = self._find_rdram(self.rom)
        if self.rdram_base is None:
            self.error = "Could not find the game's memory. Is the game running?"
            return False
        logger.info("RDRAM at 0x%X", self.rdram_base)
        return True

    def disconnect(self) -> None:
        if self._handle:
            _k32.CloseHandle(self._handle)
        self._handle = None
        self.rdram_base = None

    def is_connected(self) -> bool:
        if not self._handle:
            return False
        code = wintypes.DWORD()
        return bool(_k32.GetExitCodeProcess(self._handle, ctypes.byref(code))) \
            and code.value == 259   # STILL_ACTIVE

    def exe_dir(self) -> Optional[str]:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if self._handle and _k32.QueryFullProcessImageNameW(
                self._handle, 0, buf, ctypes.byref(size)):
            return os.path.dirname(buf.value)
        return None

    # -- raw process memory ---------------------------------------------------

    def _read(self, address: int, size: int) -> Optional[bytes]:
        buf = ctypes.create_string_buffer(size)
        got = ctypes.c_size_t()
        if _k32.ReadProcessMemory(self._handle, ctypes.c_void_p(address), buf,
                                  size, ctypes.byref(got)) and got.value == size:
            return buf.raw
        return None

    def _regions(self) -> Iterator[tuple[int, int]]:
        """(base, size) of every committed, readable region."""
        mbi = MEMORY_BASIC_INFORMATION()
        address = 0
        while _k32.VirtualQueryEx(self._handle, ctypes.c_void_p(address),
                                  ctypes.byref(mbi), ctypes.sizeof(mbi)):
            base = mbi.BaseAddress or 0
            if (mbi.State == MEM_COMMIT and not mbi.Protect & PAGE_GUARD
                    and mbi.Protect != PAGE_NOACCESS and mbi.Protect):
                yield base, mbi.RegionSize
            address = base + mbi.RegionSize
            if address >= 0x7FFFFFFF0000:
                break

    # -- locating the ROM and RDRAM --------------------------------------------

    def _rom_from_memory(self) -> Optional[bytes]:
        """The ROM image Project64 holds in memory, if it is Stadium."""
        for base, size in self._regions():
            if size < 0x100000:
                continue
            head = self._read(base, 0x40)
            if not head or head[:4] not in _ROM_MAGICS:
                continue
            try:
                if text._to_z64(head)[0x20:0x34].strip() != config.ROM_TITLE:
                    continue
                raw = self._read(base, min(size, 0x4000000))
                if raw:
                    return text._to_z64(raw)
            except ValueError:
                continue
        return None

    def _rom_from_disk(self) -> Optional[bytes]:
        """Look where Project64 keeps its games, then in config.ROM_DIR."""
        folders = []
        exe_dir = self.exe_dir()
        cfg = os.path.join(exe_dir, "Config", "Project64.cfg") if exe_dir else ""
        if os.path.isfile(cfg):
            with open(cfg, encoding="latin-1") as f:
                folders += re.findall(r"(?m)^Directory=(.+)$", f.read())
        here = sys.executable if getattr(sys, "frozen", False) else __file__
        folders += [config.ROM_DIR, os.path.dirname(os.path.abspath(here))]
        for folder in folders:
            if folder and os.path.isdir(folder):
                rom = text.find_rom(folder, config.ROM_TITLE)
                if rom:
                    return rom
        return None

    def _find_rdram(self, rom: bytes) -> Optional[int]:
        """RDRAM holds the ROM's boot code at the game's entry point."""
        signature = _swap_words(rom[BOOT_CODE_ROM:BOOT_CODE_ROM + 0x40])
        entry = int.from_bytes(rom[8:12], "big")
        # Some boot chips offset the entry point stored in the header.
        offsets = [e - 0x80000000 for e in (entry, entry - 0x100000, entry - 0x200000)
                   if 0x80000000 <= e < 0x80400000]
        if 0x400 not in offsets:
            offsets.append(0x400)

        def check(hit: int) -> Optional[int]:
            for off in offsets:
                base = hit - off
                size = self._read(base + OS_MEM_SIZE, 4) if base > 0 else None
                if size and int.from_bytes(size, "little") in (0x400000, 0x800000):
                    return base
            return None

        regions = list(self._regions())
        # Fast path: RDRAM usually starts its own region.
        for base, size in regions:
            if size >= 0x400000:
                for off in offsets:
                    if self._read(base + off, len(signature)) == signature:
                        return base
        # Slow path: look for the boot code anywhere.
        chunk = 0x1000000
        for base, size in regions:
            for start in range(0, size, chunk):
                data = self._read(base + start, min(chunk, size - start))
                pos = data.find(signature) if data else -1
                while pos >= 0:
                    found = check(base + start + pos)
                    if found is not None:
                        return found
                    pos = data.find(signature, pos + 4)
        return None

    # -- RDRAM access (host byte order; see n64.N64Memory) -----------------------

    def read_bytes(self, n64_addr: int, size: int) -> Optional[bytes]:
        if self.rdram_base is None:
            return None
        if n64_addr >= 0xA0000000:
            n64_addr -= 0xA0000000
        elif n64_addr >= 0x80000000:
            n64_addr -= 0x80000000
        if n64_addr < 0 or n64_addr + size > config.RDRAM_SIZE:
            return None
        return self._read(self.rdram_base + n64_addr, size)

    def scan_for_string(self, search: bytes, start: int = 0, end: int = 0) -> list[int]:
        """RDRAM offsets of `search`, as plain or word-swapped bytes."""
        data = self.read_bytes(start, (end or config.RDRAM_SIZE) - start)
        if not data:
            return []
        padded = search + b"\x00" * (-len(search) % 4)
        hits = []
        for needle in {search, _swap_words(padded)[:len(search)]}:
            pos = data.find(needle)
            while pos >= 0:
                hits.append(start + pos)
                pos = data.find(needle, pos + 1)
        return sorted(hits)
