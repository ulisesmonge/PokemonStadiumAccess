"""
Runtime configuration for Pokémon Stadium Access.
"""

# Process name to attach to. Same name for Project64 release and Debug Edition.
PROCESS_NAME = "Project64.exe"

# N64 RDRAM size for Pokémon Stadium (no Expansion Pak).
RDRAM_SIZE = 0x00400000  # 4 MB

# Fixed RDRAM address. Set this in Project64.cfg under [default]:
#     Fixed Rdram Address=536870912
# That maps RDRAM at 0x20000000 in the emulator's process, which lets us skip
# the auto-discovery scan entirely. If unset (None), MemoryReader falls back
# to scanning memory regions and ROM signatures.
FIXED_RDRAM_ADDRESS = 0x20000000

# Discovered memory addresses live here as they are found via Project64
# Debug Edition's Cheat Search / Memory Viewer / breakpoints. None for now.
SCREEN_STATE_ADDR = None
MAIN_MENU_CURSOR_ADDR = None
