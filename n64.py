"""
N64-order view over Project64's RDRAM.

Project64 keeps RDRAM in host byte order (every 4-byte word reversed).
This wrapper hides that: every method takes an N64 address (0x80xxxxxx
or a plain RDRAM offset) and returns big-endian values exactly as the
game sees them.

It also resolves "fragment" addresses. Stadium links most of its code
and data at fake addresses 0x81000000+ and relocates them at load time;
the table gFragments says where each one currently lives.
"""

from array import array
from typing import Callable, Optional

RDRAM_SIZE = 0x400000
G_FRAGMENTS = 0x800A58F0   # struct { u32 vaddr; u32 size; } [240]

RawRead = Callable[[int, int], Optional[bytes]]


class N64Memory:
    def __init__(self, raw_read: RawRead, size: int = RDRAM_SIZE) -> None:
        self._raw = raw_read
        self.size = size

    # -- addresses ---------------------------------------------------------

    def offset(self, addr: int) -> Optional[int]:
        """RDRAM offset for a fixed address, or None if outside RDRAM."""
        if addr >= 0xA0000000:
            addr -= 0xA0000000
        elif addr >= 0x80000000:
            addr -= 0x80000000
        return addr if 0 <= addr < self.size else None

    def is_ptr(self, value: Optional[int]) -> bool:
        return (value is not None and 0x80000000 <= value < 0x80000000 + self.size)

    def frag(self, link_addr: int) -> Optional[int]:
        """Resolve a link-time fragment address (0x81000000+) to where it
        is loaded now. None when that fragment is not loaded."""
        if not (0x81000000 <= link_addr < 0x90000000):
            return link_addr
        frag_id = ((link_addr & 0x0FF00000) >> 20) - 0x10
        base = self.u32(G_FRAGMENTS + frag_id * 8)
        if not self.is_ptr(base):
            return None
        # Every loaded fragment starts with a header carrying this magic;
        # it guards against a stale table entry.
        if self.read(base + 8, 8) != b"FRAGMENT":
            return None
        return base + (link_addr & 0xFFFFF)

    def frag_loaded(self, link_addr: int) -> bool:
        return self.frag(link_addr) is not None

    # -- raw reads ---------------------------------------------------------

    def read(self, addr: int, size: int) -> Optional[bytes]:
        """`size` bytes at `addr`, in N64 (big-endian) order."""
        if addr >= 0x81000000 and addr < 0x90000000:
            resolved = self.frag(addr)
            if resolved is None:
                return None
            addr = resolved
        off = self.offset(addr)
        if off is None or size <= 0 or off + size > self.size:
            return None
        start = off & ~3
        end = (off + size + 3) & ~3
        raw = self._raw(start, end - start)
        if not raw or len(raw) != end - start:
            return None
        words = array("I", raw)
        words.byteswap()
        data = words.tobytes()
        return data[off - start:off - start + size]

    def u8(self, addr: int) -> Optional[int]:
        d = self.read(addr, 1)
        return d[0] if d else None

    def s8(self, addr: int) -> Optional[int]:
        v = self.u8(addr)
        return None if v is None else (v - 256 if v > 127 else v)

    def u16(self, addr: int) -> Optional[int]:
        d = self.read(addr, 2)
        return int.from_bytes(d, "big") if d else None

    def s16(self, addr: int) -> Optional[int]:
        d = self.read(addr, 2)
        return int.from_bytes(d, "big", signed=True) if d else None

    def u32(self, addr: int) -> Optional[int]:
        d = self.read(addr, 4)
        return int.from_bytes(d, "big") if d else None

    def s32(self, addr: int) -> Optional[int]:
        d = self.read(addr, 4)
        return int.from_bytes(d, "big", signed=True) if d else None

    def ptr(self, addr: int) -> Optional[int]:
        """Read a pointer; None unless it points inside RDRAM."""
        v = self.u32(addr)
        return v if self.is_ptr(v) else None

    def cstring(self, addr: int, max_len: int = 256) -> Optional[bytes]:
        """NUL-terminated bytes at `addr` (terminator not included)."""
        off = self.offset(addr) if addr < 0x81000000 else None
        if off is None:
            resolved = self.frag(addr)
            if resolved is None:
                return None
            off = self.offset(resolved)
            if off is None:
                return None
        max_len = min(max_len, self.size - off)
        d = self.read(0x80000000 + off, max_len)
        if d is None:
            return None
        end = d.find(b"\x00")
        return d if end < 0 else d[:end]
