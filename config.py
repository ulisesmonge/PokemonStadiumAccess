"""
Runtime configuration for Pokémon Stadium Access.
"""

import os

# Process name to attach to. Same name for Project64 release and Debug Edition.
PROCESS_NAME = "Project64.exe"

# N64 RDRAM size for Pokémon Stadium (no Expansion Pak).
RDRAM_SIZE = 0x00400000  # 4 MB

# Title in the ROM header of the supported game (USA version).
ROM_TITLE = b"POKEMON STADIUM"

# Optional extra folder to look for the ROM in (.z64/.n64/.v64 or .zip).
# Normally not needed: the ROM is taken from Project64 itself.
ROM_DIR = os.path.join(os.path.expanduser("~"), "Documents", "JuegosN64")

# Seconds between polls of the game state.
POLL_INTERVAL = 0.05

# Battle sides whose move and Pokémon lists are read aloud. None = every
# side the game says is played by a person. Use (0,) or (1,) to force one.
PLAYER_SIDES = None

# Query keys, active only while the Project64 window has focus. Pick keys
# that are not mapped to the N64 controller in Project64.
HOTKEYS = {
    "hp": "H",        # HP of both Pokémon
    "status": "E",    # status and stat changes
    "moves": "M",     # moves and PP
    "team": "T",      # your team
    "repeat": "R",    # repeat the last thing spoken
}
