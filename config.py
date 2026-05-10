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
# Main-menu cursor "column-ish" byte (responds to all four directions
# but the two right-side options share value 110, so 0x081722 alone is
# not a unique key). The neighbouring 0x081710 byte responds to U/D and
# disambiguates rows; together they form a unique tuple per option.
MAIN_MENU_CURSOR_ADDR = 0x081722
MAIN_MENU_ROW_ADDR = 0x081710

# (cursor_byte, row_byte) -> label spoken by NVDA. Positional names for
# now; replace with actual menu option names as the user identifies
# each one by entering it.
MAIN_MENU_LABELS: dict[tuple[int, int], str] = {
    (101, 32):  "Opción de arriba",
    (97, 114):  "Fila uno columna uno",
    (111, 116): "Fila uno columna dos",
    (110, 116): "Fila uno columna tres",
    (110, 97):  "Fila dos columna tres",
    (112, 117): "Fila dos columna dos",
    (46, 111):  "Fila dos columna uno",
}

# How often the live announcer polls the cursor (seconds).
CURSOR_POLL_INTERVAL = 0.05
