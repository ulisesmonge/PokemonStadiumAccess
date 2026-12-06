# Pokémon Stadium Access

Accessibility mod for *Pokémon Stadium* (Nintendo 64, USA version)
played on Project64. It reads the game's memory and speaks menus and
battles through your screen reader (NVDA, JAWS or SAPI), so the game
can be played without sight. Nothing is installed into the game or the
emulator, and no OCR is used: what you hear is the game's own text.

## What you need

- Windows 10 or 11.
- Project64 3.0.
- Your own Pokémon Stadium (USA) ROM.
- A screen reader. NVDA is the one it is tested with.

## Download and run

1. Download `PokemonStadiumAccess-0.2.3.zip` from the
   [latest release](https://github.com/ulisesmonge/PokemonStadiumAccess/releases/latest).
2. Extract the zip anywhere. Keep the `_internal` folder next to
   `PokemonStadiumAccess.exe`.
3. Open Project64 and load Pokémon Stadium.
4. Run `PokemonStadiumAccess.exe`. You should hear
   "Pokémon Stadium Access ready."
5. Switch back to the Project64 window and play.

To stop the mod, close its window or press `Ctrl+C` in it.

No Project64 settings need to be changed, and Python is not needed.

## Keys

They work only while the Project64 window has focus.

- `H`: HP of both Pokémon.
- `E`: status and stat changes.
- `M`: your moves, with the C button, type and PP left for each.
- `T`: your team, with the button that switches to each Pokémon.
- `Y`: the opponent: their team while you choose your Pokémon, their
  Pokémon in play during battle.
- `R`: repeat the last thing spoken.

In battle the game has no cursor: each C button picks a move directly,
so press `M` to hear which button is which.

## Customizing

Two text files next to `PokemonStadiumAccess.exe` can be edited with
Notepad. Restart the mod after saving.

- `keys.json`: the key for each command. Change only the part after
  the colon, for example `"hp": "F5"`. You can use letters, digits,
  `F1` to `F12`, `Space`, `Tab`, `Backspace`, `Insert`, `Delete`,
  `Home`, `End`, `PageUp`, `PageDown`, the arrows `Left`, `Right`, `Up`
  and `Down`, `Numpad0` to `Numpad9`, and the comma, period, minus and
  plus keys. Pick keys that are not mapped to the controller in
  Project64.
- `messages.json`: everything the mod says in its own words, such as
  "Your turn" or the HP announcements. Change only the text after each
  colon. Words in braces, like `{name}` or `{hp}`, are filled in by
  the mod: keep them spelled as they are, move them around or leave
  them out as you like. Text that comes from the game itself (Pokémon,
  moves, menus, battle messages) is not in this file.

If a file has a mistake, the mod tells you at startup and uses the
original values. To start over, delete the file and extract it again
from the zip.

## What is read

- Menus: title, main menu, area select, options, cups, Free Battle,
  Gym Leader Castle, Event Battle, team selection, Kids Club menus,
  Victory Palace, rules, prizes and the credits.
- The Pokémon Lab (Pokédex, PC and trade machine) and the Gallery.
- Before a battle: the opponent and their Pokémon. Summaries with
  types, stats and moves.
- Battle: the game's messages, HP lost or gained after each hit, your
  turn, the move list with types and PP, the Pokémon list, and who
  won.

Not covered yet: the Kids Club mini-games themselves. Other ROM
versions (Europe, Japan) and Pokémon Stadium 2 are not supported.

`CHANGELOG.txt` lists what each version added.

This is version 0.2.3, an early release. Please report anything that is
read wrong or not read at all in the
[issue tracker](https://github.com/ulisesmonge/PokemonStadiumAccess/issues),
saying which screen you were on.

## Troubleshooting

- **Windows says it protected your PC.** The program is not signed.
  Choose "More info", then "Run anyway".
- **"Project64 is not running" or nothing is spoken.** Start Project64
  and load the game first, then start the mod.
- **Project64 runs as administrator.** Then run the mod as
  administrator too.
- **A key does nothing.** The Project64 window must have focus. If the
  key is also mapped to the controller in Project64, change one of
  them (see "Customizing").
- **The window closes or shows an error.** The window prints each error
  once. Copy that text into your report.

## Running from source

You need Python 3.10 or newer.

```
git clone https://github.com/ulisesmonge/PokemonStadiumAccess.git
cd PokemonStadiumAccess
python -m pip install -r requirements.txt
python main.py
```

The only dependency is `accessible_output2`. `keys.json` and
`messages.json` are read from the same folder as `main.py`.

## Building the executable

```
build.bat
```

This installs PyInstaller, builds `dist\PokemonStadiumAccess\` and
packs it as `dist\PokemonStadiumAccess-<version>.zip`. The version
number is `__version__` in `main.py`.

## Publishing a release

1. Set `__version__` in `main.py` and the zip name in this file.
2. Run `build.bat` and test the executable in `dist`.
3. Commit, push, and create the release with the
   [GitHub CLI](https://cli.github.com):

```
gh release create v0.2.3 dist\PokemonStadiumAccess-0.2.3.zip --title "Pokémon Stadium Access 0.2.3" --generate-notes
```

## How it works

A single Python process attaches to Project64, finds the console's RAM
and the ROM image by itself, and polls the game state. Addresses and
struct layouts come from the
[pret/pokestadium](https://github.com/pret/pokestadium) decompilation.
`CLAUDE.md` has the technical notes, and each module starts with a
description of what it reads.

## License

MIT, see `LICENSE`. This covers the mod's code only. No game data is
included: you need your own copy of the game. Pokémon and Pokémon
Stadium are trademarks of Nintendo, Creatures and GAME FREAK; this
project is not affiliated with them.
