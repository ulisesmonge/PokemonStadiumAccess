# Pokémon Stadium Access — project notes

## Goal
Accessibility layer for *Pokémon Stadium* (N64) so blind users can play
with NVDA. Single Python process attaches to **Project64**, reads RDRAM
with `pymem`, and speaks game text via `accessible_output2`.

## Hard requirements
- **NVDA accessibility is non-negotiable.** Don't propose tools whose UI
  isn't NVDA-friendly. BizHawk was tried and ruled out (laggy + Lua
  Console inaccessible). Project64 (release) is what's used.
- **Native feel, not OCR.** The user explicitly rejected OCR. Read game
  text from memory.
- **Brief responses.** The terminal in which the user reads the
  assistant has limited scrollback. Lead with the action; keep diffs in
  console terse so output fits in one screen.
- **Commit only on milestones**, not on every micro-edit.

## Project64 setup
Add to `Project64.cfg` under `[Settings]`:
```
Fixed Rdram Address=536870912
```
That maps RDRAM at `0x20000000`, which is what
`config.FIXED_RDRAM_ADDRESS` expects. Run Python as Administrator (Windows
needs it to read another process's memory).

## Word-swapping
Project64 stores RDRAM in **host byte order** — every 4-byte word is
reversed compared to N64 native order. To read N64-native bytes, reverse
each 4-byte chunk after `read_bytes`. A byte at process address `A` lands
at unswapped offset `(A ^ 3)` relative to a word-aligned block start.

## Discoveries (Pokémon Stadium 1, USA)

### Pokémon name table
Starts around RDRAM offset `0x0006F7D4` (Bulbasaur #001). Entry size
exactly **12 bytes**. Names are word-swapped ASCII embedded with the
dex number.

### Main "doors" menu
Layout described by user: 1 option above-left (Lab), 2×3 grid of 6
doors below, Mewtwo locked to the right of the above option.

- **`0x081722` — main-menu cursor "column" byte.** Responds to all four
  directions; takes ASCII letter values (not a clean integer index — it
  is actually a byte inside a description buffer that shifts with the
  selection). Two right-side options share value `110`.
- **`0x081710` — disambiguator (row).** Distinguishes top-right from
  bottom-right. Tuple `(0x081722, 0x081710)` is unique per option.

7 unique tuples reported by user (positional names; can be overridden
in `config.MAIN_MENU_LABELS` once user identifies which is which by
entering the option):
- `(101, 32)`  → Opción de arriba (Lab)
- `(97, 114)`  → Fila uno columna uno
- `(111, 116)` → Fila uno columna dos
- `(110, 116)` → Fila uno columna tres
- `(110, 97)`  → Fila dos columna tres
- `(112, 117)` → Fila dos columna dos
- `(46, 111)`  → Fila dos columna uno

### Description buffer
`0x081722` is **inside a description text buffer** that the game refills
when the cursor changes. Reading 4 KB at `0x081000` and un-word-swapping
yields the description for the currently selected option. Anchoring at
the cursor byte and walking outward to terminator bytes produces the
visible text.

Encoding: ASCII for `0x20–0x7E`. Newlines/scroll codes (`0x0A`, `0x0B`)
appear inside the text — render as space. Terminators are
`0x00`, `0x0C`, `0x0D`, `0xFE`, `0xFF`. Special characters confirmed:
**`0xE9` = é** (Stadium uses Latin-1 high-byte values, not the older
0x87 mapping documented elsewhere). `0xE0`/`0xE1` are PK/Mn ligatures.

A `'*'` character isn't used in real descriptions; if it appears it
marks start of adjacent buffer metadata — `main.py` truncates the text
at the first `'*'`.

### Known issues
- Some descriptions are truncated mid-word (e.g. "...four sets of ru"
  instead of "rules."). The continuation appears to live in a separate
  slot the multi-line walker doesn't reach. Increasing
  `max_null_gap` in `get_description` is the first thing to try; if
  that fails, dump raw bytes around the cut point and look for the
  rest of the string elsewhere.

## Files
- `main.py` — connects to PJ64, verifies Stadium loaded (scans for
  "POKEMON"), then live-reads the menu description from `0x081000`+4 KB
  using the cursor byte as anchor. Speaks each new description through
  NVDA. `Ctrl+C` to stop.
- `memory_reader.py` — `pymem`-based RDRAM locator and reader. Multiple
  fallback strategies (Fixed Address, large region scan, signature
  search). Already robust; rarely needs changes.
- `screen_reader.py` — thin wrapper around `accessible_output2`.
- `config.py` — process name, RDRAM size, Fixed Address, discovered
  addresses, label table.
- `diff.py` — discovery tool. Two-axis round-trip: snapshots before/
  after Right, Left, Down, Up. Filters for addresses that responded to
  both axes with different deltas. Used to find `0x081722` and
  `0x081710`.
- `scan.py` — searches RDRAM for ASCII strings (plain and
  word-swapped). Used to find the Pokémon name table and the
  description buffer region.

## Conventions
- Don't introduce file logging or NVDA-speaking convenience features in
  helper scripts unless the user asks. The terminal output is fine.
- Don't pre-build mappings/tables for things the user can identify
  themselves later. Keep position-based placeholder labels when the
  real game-side names aren't known yet.
- Prefer reading actual game text from memory over hard-coded labels.
  The user wants the experience to feel native, not paraphrased.
