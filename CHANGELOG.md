# Changelog

## 0.2.3 (December 5, 2026)

### After a battle

- The menu after a lost battle was not read ("Re-enter", "Re-start
  at this GYM", "Quit"). The same fault silenced the other menus of
  that kind, in the cups as well: "Continue / Save / Re-enter / From
  the start / Quit", "Try once more / Change team combination / Quit"
  and "Battle again / Quit". Checked in the game on the Gym Leader
  Castle menu; the others use the same reading.

## 0.2.2 (December 5, 2026)

This fix was checked against simulated memory only, not yet in the
game. If HP changes are still spoken too early, please report what
happened in that battle.

### Battles

- HP changes could be spoken as soon as you gave the order, before
  the hit was shown, for the rest of a battle. This happened after a
  turn where the HP bar took more than about ten seconds to catch up.
  A slow turn no longer causes it, and if it does happen the mod goes
  back to waiting for the bar as soon as the bar moves again.

## 0.2.1 (December 5, 2026)

This addition was worked out from the game's decompiled source
(pret/pokestadium) and has not been played through yet. Not every
screen has been tested; we are still working on covering the ones
that remain. If something is read wrong or not at all, please report
the screen you were on.

### Gym Leader Castle

- The map says "Cleared" after a gym you have already beaten, and
  after the Elite Four once you have won there. The game has no mark
  for this: it only lights up the gyms that are open, and they open
  in order, so the last one you can reach is the one still to beat.
- The map says "Round 2" when you are playing the second round, as
  the mark in the corner of the screen shows.
- The word for a beaten gym can be changed in `messages.json`
  (`gym_cleared`).

## 0.2 (December 4, 2026)

Most of what is new here was written from the game's source layout and
has not been played through yet. If something is read wrong or not at
all, please report the screen you were on.

### Battle

- The move list says each move's type, as the game shows it:
  "C-Up: FLAMETHROWER, Fire, 15 PP".
- A move the menu shows as not selectable (no PP left, disabled) is
  marked "not available".
- The team list says each Pokémon's level.
- In battles with a time limit, `H` also says the time left.
- New key `Y`: the opponent's Pokémon in play.

### Before and between battles

- When the screen to choose your Pokémon opens, the mod says the
  opponent's name and their six Pokémon with levels.
- `T` on that screen now lists only your own Pokémon; `Y` lists the
  opponent's.
- A Pokémon with a nickname is said with its species too, as in
  "BUZZACE (ELECTABUZZ)", in the lists before a battle and in the
  `H`, `T` and `Y` answers during it.
- The summary of a Pokémon says its types, HP and stats, and the type
  of each move.
- The screen between battles says where you are (cup, ball and battle
  number, or gym and trainer), how many continues are left, the record
  of wins, and the saved-data panel.
- Prize messages are read: Pokémon won, receiving a gift Pokémon, and
  Pikachu learning Surf.

### Gym Leader Castle

- The map says each gym with its leader.
- After choosing a gym, the four trainers shown are read.
- The message after clearing a gym is read ("Received the key
  from...").

### Menus

- Menu Select: the Game Pak check (trainer name and ID on each
  controller, and errors), the saved battle data dialog with its
  summary, and the question before deleting it.
- Event Battle: cups with level range and description, the time
  settings, both parties with levels, and the messages about Pokémon
  that are not eligible.
- Free Battle: who plays on each side, the rules with their level
  range, and the computer's level.
- Cups: level range, description and trophies. The round screen says
  the ball instead of "Option 1 of 4".
- Rules: titles and the list of qualifying Pokémon.
- Victory Palace: the plate of each statue.
- Team selection: where the Pokémon come from, registered teams, and
  the registration menu.
- Options, battle menu and others now say their title when they open.
- The "Controller 1 is not connected" message.
- The credits, page by page.

### Pokémon Lab and Gallery

- The PC: Pokémon, Items, BOXes and List, with their summaries,
  messages and questions.
- The trade machine.
- The Gallery: sticker sheet, album, film, enlarged photo, choosing a
  Pokémon and the camera.

### Other

- `keys.json` has the new `opponent` key. `messages.json` has new
  texts; your own edited copies keep working, and anything missing in
  them is taken from the originals.
- If one screen reader fails, the others keep working and the error is
  printed once in the window.

### Not covered yet

- The Kids Club mini-games themselves.
- The question before deleting saved data in Options.
- Printing stickers once confirmed.
- Other ROM versions and Pokémon Stadium 2.

## 0.1 (December 4, 2026)

First release.

- Speaks through NVDA, JAWS or SAPI. Works with Project64 3.0 without
  changing any emulator setting.
- Menus: title, main menu, area select, options, cups, Free Battle,
  Gym Leader Castle, Event Battle, team selection, Kids Club, Gallery,
  Victory Palace, rules, and parts of the Pokémon Lab.
- Battle: the game's messages, HP lost or gained after each hit, your
  turn, the move and Pokémon lists, and who won.
- Keys: `H` HP, `E` status and stat changes, `M` moves, `T` team,
  `R` repeat.
- `keys.json` and `messages.json` can be edited to change the keys and
  everything the mod says in its own words.
