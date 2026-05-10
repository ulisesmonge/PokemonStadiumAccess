"""
Game State Detection Module for Pokémon Stadium Access.

Monitors the game's memory to detect:
- Current screen/mode (menus, battles, etc.)
- Text being displayed on screen
- Menu cursor positions
- Battle information
"""

import logging
from typing import Optional

from memory_reader import MemoryReader
from char_table import decode_text, bytes_to_hex_string
import addresses

logger = logging.getLogger(__name__)


class GameState:
    """
    Tracks the current state of the game by reading memory.
    
    This is the central module that interprets raw memory into
    meaningful game information. It needs to be continuously
    updated in the main loop.
    """
    
    def __init__(self, memory: MemoryReader):
        self.memory = memory
        
        # Current known state
        self.current_text = ""
        self.previous_text = ""
        self.text_changed = False
        
        # Text buffer location (discovered at runtime)
        self.text_buffer_addr: Optional[int] = None
        self.text_buffer_size: int = 256  # Default size to check
        
    def update(self) -> None:
        """
        Update the game state by reading memory.
        Call this every frame/poll cycle.
        """
        self._update_text()
    
    def _update_text(self) -> None:
        """Check for text changes in memory."""
        if self.text_buffer_addr is None:
            return
        
        data = self.memory.read_bytes(self.text_buffer_addr, self.text_buffer_size)
        if data is None:
            return
        
        new_text = decode_text(data)
        if new_text != self.current_text:
            self.previous_text = self.current_text
            self.current_text = new_text
            self.text_changed = True
        else:
            self.text_changed = False
    
    def get_text_if_changed(self) -> Optional[str]:
        """
        Get the current text only if it changed since last check.
        
        Returns:
            New text string, or None if unchanged
        """
        if self.text_changed and self.current_text:
            return self.current_text
        return None
    
    def explore_memory_for_text(self, search_term: str) -> list[dict]:
        """
        Search RDRAM for a specific text string.
        This is used during the exploration phase to find text buffers.
        
        Args:
            search_term: ASCII text to search for (e.g., "PIKACHU")
            
        Returns:
            List of dicts with 'address' and 'context' keys
        """
        results = []
        search_bytes = search_term.encode('ascii', errors='ignore')
        
        found = self.memory.scan_for_string(search_bytes)
        for addr in found:
            # Read surrounding context
            context_start = max(0, addr - 16)
            context_data = self.memory.read_bytes(context_start, 64)
            context_hex = bytes_to_hex_string(context_data) if context_data else "N/A"
            context_text = decode_text(context_data) if context_data else "N/A"
            
            results.append({
                "address": addr,
                "hex_address": f"0x{addr:08X}",
                "context_hex": context_hex,
                "context_text": context_text,
            })
        
        return results
    
    def dump_memory_region(self, start: int, size: int) -> Optional[str]:
        """
        Dump a memory region as hex + decoded text.
        Useful for manual exploration.
        
        Args:
            start: Start address (RDRAM offset)
            size: Number of bytes to dump
            
        Returns:
            Formatted hex dump string
        """
        data = self.memory.read_bytes(start, size)
        if not data:
            return None
        
        lines = []
        for i in range(0, len(data), 16):
            chunk = data[i:i+16]
            hex_part = " ".join(f"{b:02X}" for b in chunk)
            # Decode each byte individually for the text view
            text_part = ""
            for b in chunk:
                if 0x20 <= b <= 0x7E:
                    text_part += chr(b)
                else:
                    text_part += "."
            
            addr = start + i
            lines.append(f"0x{addr:08X}: {hex_part:<48s} | {text_part}")
        
        return "\n".join(lines)
