"""
Pokémon Stadium (USA) - Character Encoding Table

Maps N64 in-game byte values to Unicode characters.
Pokémon Stadium (International/USA) uses an encoding largely based on ISO 8859-1,
but with custom mappings for special characters (Poké Dollar, gender symbols, etc.).

References:
- TCRF: https://tcrf.net/Pokémon_Stadium_(International)
- pret/pokestadium decomp: https://github.com/pret/pokestadium
"""

# Standard printable ASCII range maps fairly directly in Pokémon Stadium (USA).
# The game uses values 0x20-0x7E similarly to standard ASCII for basic Latin chars.
# Special Pokémon-specific symbols are mapped in the extended range.

# Control characters
CHAR_NULL = 0x00       # End of string
CHAR_NEWLINE = 0x0A    # Line break
CHAR_SCROLL = 0x0B     # Scroll text
CHAR_PROMPT = 0x0C     # Wait for button press
CHAR_CLEAR = 0x0D      # Clear textbox

# Build the character table
# Start with a default mapping
CHAR_TABLE = {}

# Standard ASCII printable range (0x20-0x7E) — maps 1:1 in Pokémon Stadium USA
for i in range(0x20, 0x7F):
    CHAR_TABLE[i] = chr(i)

# Extended / Special characters used by Pokémon Stadium
SPECIAL_CHARS = {
    0x80: "Ä",
    0x81: "Ö",
    0x82: "Ü",
    0x83: "ä",
    0x84: "ö",
    0x85: "ü",
    0x86: "ß",    # German sharp s
    0x87: "é",    # Used in "Pokémon"
    0x88: "è",
    0x89: "ê",
    0x8A: "ë",
    0x8B: "à",
    0x8C: "â",
    0x8D: "ù",
    0x8E: "û",
    0x8F: "ô",
    0x90: "ï",
    0x91: "î",
    0x92: "ñ",    # Spanish ñ
    0x93: "ç",    # French ç
    0x94: "♂",    # Male symbol
    0x95: "♀",    # Female symbol
    0x96: "¥",    # Poké Dollar (displayed as ¥-like symbol)
    0x97: "×",    # Multiplication sign (used in moves like "2×")
    0x98: "…",    # Ellipsis
    0x99: "'",    # Smart quote
    0x9A: "'",    # Smart quote
    0x9B: """,   # Smart quote
    0x9C: """,   # Smart quote
    0x9D: "·",    # Middle dot
    0x9E: "—",    # Em dash
    0x9F: "–",    # En dash
    0xA0: " ",    # Non-breaking space
    0xE0: "Pk",   # PK ligature (part of "PKMN" abbreviation)
    0xE1: "Mn",   # MN ligature (part of "PKMN" abbreviation)
}

CHAR_TABLE.update(SPECIAL_CHARS)

# Control character names (for debugging)
CONTROL_CHARS = {
    CHAR_NULL: "<END>",
    CHAR_NEWLINE: "<NEWLINE>",
    CHAR_SCROLL: "<SCROLL>",
    CHAR_PROMPT: "<PROMPT>",
    CHAR_CLEAR: "<CLEAR>",
}


def decode_text(data: bytes, max_length: int = 256) -> str:
    """
    Decode a byte sequence from Pokémon Stadium's memory into readable text.
    
    Args:
        data: Raw bytes from the game's memory
        max_length: Maximum number of characters to decode
        
    Returns:
        Decoded string
    """
    result = []
    for i, byte_val in enumerate(data):
        if i >= max_length:
            break
        if byte_val == CHAR_NULL:
            break
        if byte_val in (CHAR_NEWLINE, CHAR_SCROLL, CHAR_CLEAR):
            result.append(" ")  # Replace control chars with space for speech
            continue
        if byte_val == CHAR_PROMPT:
            continue  # Skip prompt markers
        char = CHAR_TABLE.get(byte_val)
        if char:
            result.append(char)
        # Skip unknown bytes silently
    
    return "".join(result).strip()


def decode_pokemon_name(data: bytes) -> str:
    """
    Decode a Pokémon name from memory.
    Pokémon names are typically null-padded to a fixed length.
    
    Args:
        data: Raw bytes of the name (typically 10 bytes)
        
    Returns:
        Decoded Pokémon name
    """
    return decode_text(data, max_length=10)


def bytes_to_hex_string(data: bytes) -> str:
    """
    Convert bytes to a hex string for debugging.
    
    Args:
        data: Raw bytes
        
    Returns:
        Hex string like "41 42 43"
    """
    return " ".join(f"{b:02X}" for b in data)
