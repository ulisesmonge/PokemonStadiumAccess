"""
Known memory addresses for Pokémon Stadium (USA).

These addresses are relative to the start of N64 RDRAM (0x80000000 in N64 address space).
When reading from the emulator, subtract 0x80000000 to get the RDRAM offset.

IMPORTANT: Many of these addresses need to be discovered through reverse engineering.
The pret/pokestadium decomp is still WIP, so we'll build this file incrementally
as we discover and verify addresses.

References:
- pret/pokestadium: https://github.com/pret/pokestadium
- TCRF: https://tcrf.net/Pokémon_Stadium_(International)
"""

# =============================================================================
# ROM Header / Identification
# =============================================================================
# These can be used to verify we're looking at the right game

# Game ID in ROM header (at RDRAM offset when ROM is loaded)
# "POKEMON STADIUM" should appear in the ROM header
ROM_TITLE_OFFSET = 0x20        # ROM title starts at 0x80000020
ROM_TITLE_LENGTH = 20          # Title is 20 bytes

# Game code: "NPSM" for Pokémon Stadium USA
ROM_GAME_CODE_OFFSET = 0x3B    # Game code at 0x8000003B
ROM_GAME_CODE_LENGTH = 4

# =============================================================================
# Text System Addresses (TO BE DISCOVERED)
# =============================================================================
# These need to be found through memory exploration.
# The text rendering system loads text into a buffer before displaying it.
# We need to find:
# 1. The text buffer where the current displayed text is stored
# 2. A flag/state indicator that tells us when text is being displayed

# Placeholder addresses — will be updated through exploration
# Strategy: search RDRAM for known text strings during gameplay

# TEXT_BUFFER_ADDR = None        # Address of the current text buffer
# TEXT_BUFFER_SIZE = None        # Size of the text buffer  
# TEXT_DISPLAY_FLAG = None       # Flag indicating text is on screen

# =============================================================================
# Game State Addresses (TO BE DISCOVERED)
# =============================================================================
# GAME_STATE_ADDR = None         # Current game state (menu, battle, etc.)
# MENU_CURSOR_ADDR = None        # Current menu cursor position
# BATTLE_STATE_ADDR = None       # Battle sub-state

# =============================================================================
# Battle Information (TO BE DISCOVERED)
# =============================================================================
# PLAYER_POKEMON = {
#     "name": None,              # Address of player's active Pokémon name
#     "hp_current": None,        # Current HP
#     "hp_max": None,            # Max HP
#     "level": None,             # Level
#     "status": None,            # Status condition
# }
# 
# ENEMY_POKEMON = {
#     "name": None,
#     "hp_current": None,
#     "hp_max": None,
#     "level": None,
#     "status": None,
# }
#
# MOVE_NAMES = None              # Base address of move name table
# POKEMON_NAMES = None           # Base address of Pokémon name table

# =============================================================================
# Memory exploration ranges
# =============================================================================
# Useful ranges to scan when looking for text in RDRAM

# Main RAM area where game data typically lives
GAME_DATA_START = 0x00000000
GAME_DATA_END = 0x00400000     # End of 4MB RDRAM

# Common areas where text buffers are found in N64 games
# These are just starting points for exploration
LIKELY_TEXT_REGIONS = [
    (0x00100000, 0x00200000),  # Often used for dynamic data
    (0x00200000, 0x00300000),  # Another common region
    (0x00050000, 0x00100000),  # Early RAM region
]

# Known strings to search for in memory (to help locate text system)
SEARCH_STRINGS = {
    # Menu/UI strings that appear in the game
    "POKEMON STADIUM": b"POKEMON STADIUM",
    "BATTLE": b"BATTLE",
    "CONTINUE": b"CONTINUE",
    "ITEMS": b"ITEMS",
    "SELECT": b"SELECT",
    # Pokémon names (all caps in Stadium)
    "PIKACHU": b"PIKACHU",
    "CHARIZARD": b"CHARIZARD",
    "MEWTWO": b"MEWTWO",
    "BULBASAUR": b"BULBASAUR",
}
