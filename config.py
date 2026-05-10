"""
Configuration for Pokémon Stadium Access.
"""

# Project64 process name
PROCESS_NAME = "Project64.exe"

# Polling rate in seconds (how often we check for new text)
# ~16ms = approx 60 checks/second
POLL_INTERVAL = 0.016

# Text polling is less frequent since text doesn't change every frame
TEXT_POLL_INTERVAL = 0.05  # 50ms = 20 checks/second

# Whether to interrupt the current speech when new text arrives
INTERRUPT_SPEECH = True

# Enable debug output to console
DEBUG = True

# N64 RDRAM size
# Pokemon Stadium uses 4MB RDRAM (no expansion pak)
RDRAM_SIZE = 0x00400000  # 4MB

# Fixed RDRAM Address for Project64
# Set this to 0x20000000 after configuring Project64.cfg:
#   In [default] section, add: Fixed Rdram Address=536870912
# This makes RDRAM always appear at 0x20000000 in process memory
FIXED_RDRAM_ADDRESS = 0x20000000

# Known signature bytes at RDRAM start to help locate it
# This is the first 4 bytes of the N64 header loaded into RAM
N64_HEADER_SIGNATURE = bytes([0x80, 0x37, 0x12, 0x40])

# Language setting
LANGUAGE = "en"  # "en" for English, "es" for Spanish (future)
