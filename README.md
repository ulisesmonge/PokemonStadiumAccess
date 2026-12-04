# Pokémon Stadium Access

Accessibility layer for *Pokémon Stadium* (N64, USA version) on
Project64. It reads the game's memory and speaks menus and battles
through your screen reader (NVDA, JAWS or SAPI).

## Requirements

- Windows, Project64 3.0, and the Pokémon Stadium (USA) ROM.
- Python 3.10 or newer.

## Install

```
python -m pip install -r requirements.txt
```

No Project64 settings need to be changed.

## Use

1. Open Project64 and load Pokémon Stadium.
2. Run `python main.py`. You should hear "Pokémon Stadium Access ready."
3. Switch back to the Project64 window and play. `Ctrl+C` stops it.

If Project64 runs as administrator, run `main.py` as administrator too.

## Keys

They work only while the Project64 window has focus. Change them in
`config.py` if they clash with your controller mapping.

- `H`: HP of both Pokémon.
- `E`: status and stat changes.
- `M`: your moves, with the C button for each and PP left.
- `T`: your team, with the button that switches to each Pokémon.
- `R`: repeat the last thing spoken.

## What is read

- Menus: title, main menu, area select, options, cups, Free Battle,
  Gym Leader Castle, Event Battle, team selection, Kids Club, Gallery,
  Victory Palace, rules, and parts of the Pokémon Lab.
- Battle: the game's messages, HP lost or gained after each hit, your
  turn, the move and Pokémon lists, and who won.

Not covered: the Kids Club mini-games themselves, some Lab and Gallery
sub-screens. Other ROM versions (Europe, Japan) and Stadium 2 are not
supported.

## License

MIT, see `LICENSE`. This covers the mod's code only. No game data is
included: you need your own copy of the game.
