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
None. `memory_reader.py` finds everything by itself (verified live on
Project64 3.0, no administrator rights):
- The ROM image is read from Project64's own memory (fallback: the
  game folder in `Project64.cfg`, then `config.ROM_DIR`).
- RDRAM is located by searching the process for the ROM's boot code
  (ROM `0x1000`), which the console copies to the entry point
  (`0x80000400`), then checking `osMemSize` at `+0x318`.

The only dependency is `accessible_output2`. Keep it that way: the mod
will be shared with other blind players, so setup must stay trivial
(no emulator config edits, no admin, no manual paths).

## Word-swapping
Project64 stores RDRAM in **host byte order** — every 4-byte word is
reversed compared to N64 native order. To read N64-native bytes, reverse
each 4-byte chunk after `read_bytes`. A byte at process address `A` lands
at unswapped offset `(A ^ 3)` relative to a word-aligned block start.

## Approach (since Dec 2026)
Addresses come from the **pret/pokestadium decompilation**
(github.com/pret/pokestadium), not from blind diffing. Almost nothing
there is named, but the C code gives exact struct layouts. Game text
(names, menu strings, battle templates) is read from the **ROM file**
in `config.ROM_DIR`; live state is read from RDRAM.

### Fragments
Most code/data is linked at fake addresses `0x81000000+` and relocated
at load. `gFragments` (`0x800A58F0`, 240 entries of `{u32 vaddr, u32
size}`) maps them: id = `((addr & 0x0FF00000) >> 20) - 0x10`, real
address = `gFragments[id].vaddr + (addr & 0xFFFFF)`. A loaded fragment
has the magic `"FRAGMENT"` at base+8. `N64Memory.read` resolves these
transparently, so code uses the decomp's link-time addresses (the
`D_8xxxxxxx` names).

### Fixed addresses
- `gCurrentGameState` `0x80075668` (s32; enum in decomp
  `include/variables.h`).
- `D_800AE540` game data: +0 mode, +4 four teams of 0x21C (+2 count,
  +0x1C six Pokémon of 0x54). Pokémon struct is the Gen-1 layout:
  +0 species, +2 HP, +5 status, +9 moves[4], +0x20 PP[4], +0x24 level,
  +0x26 max HP, +0x30 nickname. Also +6/+7 types, +0x28 four stats;
  team +8 trainer name.
- `D_80072B00` move table (ROM `0x73700`): 6 bytes per move, type at
  +3. Type ids map to text file 38 as `func_800219FC` does (ids from
  0x14 up, minus 0xB). Types are spoken only where the game shows
  them: summary panels and the battle move menu.

### Text archive
ROM `0x783760`, 46 string tables. File = `u32 count`, `u32
offsets[count]`, NUL-terminated strings. 30 battle messages, 36 species
(index = id-1), 37 moves (id-1), 41 statuses. Menu files are noted in
`menus.py`. Encoding: ASCII, `0x0A` newline, `0xE9` é, `#NN`
placeholders.

### Battle (fragment 62)
- `D_84390010`: two pointers, one per side. Active Pokémon data at
  side+0x68C (HP +0x698, max +0x6B4, status +0x6A1, moves +0x6AB,
  PP +0x6BE, stat stages +0x6E8). Menu state side+0x664 (1 moves,
  2 Pokémon list, 4 forfeit). Team pointer side+0x724.
- `D_843901A0` → message state; text on screen at +0x48 (64 bytes).
- `D_84390240` → flow; +0x1C mode (1 = choosing commands).
- No cursors in battle: buttons pick directly (see `battle.py`).

### Status
Everything above was derived from source and exercised only against
simulated memory. Verified live so far: connection, title, Menu Select. The rest is **not yet verified against the running game**; when
something reads wrong live, check the offsets in the decomp first.
Not covered yet: the nine Kids Club mini-games themselves (only
their menus and instructions are read), the Options "delete saved
data" confirmation (no static says it is open), the gallery print
run (fragment 49), and pictures in general. Stadium 2 is not
started.

Cursors that live in stack locals (suspend-data and delete dialogs,
Surfing Pikachu reward) are read by `menus_more._parked`: the game
thread sleeps in `osRecvMesg` each frame, so its saved context
gives the waiting function and its frame. Unverified live; each
reader has a fallback without the cursor.

Screens with a banner besides their cursor (rival's team in order
select, cup/gym and battle number between battles) register it in
`screens.INTROS`; `main.py` says it once each time the screen opens.

### Lab widgets
The Lab (fragments 22/23/28) has no static cursors except the Pokédex
root `D_88826940`. Its screens are widget trees in a per-screen pool:
walk `gMainPool.listHeadL` (`0x800A60D8`) back to the newest block
whose pool header has `*(P+0x20) == P+0x28`; the root is `P+0x30`.
List widget: cursor s32 +0x38, descriptor +0x2C. See `lab.py`.

The old description-buffer notes (`0x081722`, `0x081710`) are obsolete;
`diff.py` and `scan.py` remain as discovery tools.

## Files
- `main.py` — loop: battle tracker, else menu focus; hotkeys.
- `n64.py` — big-endian view of RDRAM + fragment resolution.
- `text.py` — ROM text archive and character decoding.
- `party.py` — Pokémon/team structs and name helpers.
- `menus.py`, `menus_extra.py`, `menus_more.py`, `lab.py`, `lab_pc.py`,
  `lab_gallery.py` — one reader per menu screen (cursor → game string).
- `screens.py` — reader priority order; `current_focus`.
- `battle.py` — messages, HP deltas, move/team lists, queries.
- `hotkeys.py` — key polling, only while Project64 has focus.
- `memory_reader.py` — ctypes process reader; finds ROM and RDRAM
  automatically (host byte order).
- `screen_reader.py` — thin wrapper around `accessible_output2`.
- `config.py` — player sides, poll interval.
- `keys.json`, `messages.json` — the query keys and every text the mod
  says in its own words; the player can edit them. `userdata.py` loads
  them (`t("key", ...)`, `items("key")`) and falls back to the originals.
- `build.bat` — PyInstaller build; makes the release zip in `dist`.
- `diff.py`, `scan.py` — discovery tools.

## Conventions
- Everything the mod speaks on its own (HP changes, button names,
  "Your turn"...) is in **English**, to match the USA ROM's text. The
  user asked for this; don't mix Spanish into spoken output.
- Never hard-code a spoken string or a key: add it to `messages.json`
  / `keys.json` and use `t()`. The user wants all of it editable.
- Don't introduce file logging or NVDA-speaking convenience features in
  helper scripts unless the user asks. The terminal output is fine.
- Don't pre-build mappings/tables for things the user can identify
  themselves later. Keep position-based placeholder labels when the
  real game-side names aren't known yet.
- Prefer reading actual game text from memory over hard-coded labels.
  The user wants the experience to feel native, not paraphrased.
