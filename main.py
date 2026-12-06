"""
Pokémon Stadium Access — speaks menus and battles through the screen reader.

Connects to Project64, then polls the game: the highlighted menu option,
battle messages, HP changes, and the query hotkeys (see keys.json).

Usage:
    python main.py
    Ctrl+C to stop.
"""

import sys
import time
import traceback

import config
import menus
import party
import screens
import text
import userdata
from battle import Battle
from hotkeys import Hotkeys
from memory_reader import MemoryReader
from n64 import N64Memory
from screen_reader import ScreenReader
from userdata import t

__version__ = "0.2.1"

GAME_STATE = 0x80075668   # gCurrentGameState


class App:
    def __init__(self, mem: N64Memory, txt: text.RomText, sr: ScreenReader,
                 hotkeys: Hotkeys) -> None:
        self.mem = mem
        self.txt = txt
        self.sr = sr
        self.hotkeys = hotkeys
        self.battle = Battle(mem, txt, self.say, config.PLAYER_SIDES)
        self.last_spoken = ""
        self._focus: tuple[str | None, str | None] = (None, None)
        self._intro_said: str | None = None
        self._battle_ticks = 0

    def say(self, message: str, interrupt: bool = True) -> None:
        if not message:
            return
        print(f"  {message}")
        self.sr.speak(message, interrupt=interrupt)
        self.last_spoken = message

    def tick(self) -> None:
        in_battle = self.battle.poll()
        if not in_battle:
            focus = screens.current_focus(self.mem, self.txt)
            # A screen's banner can fill in a moment after it opens:
            # say it with the first text if it is there, else when it is.
            intro = self._intro(focus[0])
            if focus != self._focus and focus[1]:
                if focus[0] not in screens.INTROS:
                    self._intro_said = None
                self.say(f"{intro.rstrip('.')}. {focus[1]}" if intro else focus[1])
            elif intro:
                self.say(intro, interrupt=False)
            self._focus = focus
            self._battle_ticks = 0
        else:
            # A battle that is really on, not a stray read while loading.
            self._battle_ticks += 1
            if self._battle_ticks >= 20:
                self._intro_said = None
        for command in self.hotkeys.poll():
            self._command(command, in_battle)

    def _intro(self, screen: str | None) -> str:
        """What the screen shows besides its cursor (the rival and their
        team, the battle banner...), once each time it opens."""
        reader = screens.INTROS.get(screen or "")
        if reader is None:
            return ""
        # Screens flicker while they load, so "once" goes by the text:
        # it is forgotten when a battle starts or another screen speaks.
        intro = reader(self.mem, self.txt)
        if not intro or intro == self._intro_said:
            return ""
        self._intro_said = intro
        return intro

    def _command(self, command: str, in_battle: bool) -> None:
        if command == "repeat":
            self.say(self.last_spoken)
        elif in_battle:
            self.say(getattr(self.battle, command)())
        elif command == "team":
            self.say(menus.order_select_help(self.mem, self.txt)
                     or t("no_team_data"))
        elif command == "opponent":
            self.say(menus.order_select_intro(self.mem, self.txt)
                     or t("no_team_data"))
        elif command == "moves" and menus.focused_mon:
            mon = menus.focused_mon
            self.say(f"{party.mon_name(self.txt, mon)}: {menus.mon_moves(self.txt, mon)}")
        elif command == "moves":
            self.say(menus.order_select_moves(self.mem, self.txt)
                     or t("no_pokemon_selected"))
        else:
            self.say(t("battle_only"))


def main() -> int:
    print(f"Pokémon Stadium Access {__version__}")
    sr = ScreenReader()
    sr.initialize()

    reader = MemoryReader()
    if not reader.connect():
        sr.speak(reader.error)
        print(f"[FAIL] {reader.error}")
        return 1
    txt = text.RomText(reader.rom)
    mem = N64Memory(reader.read_bytes, config.RDRAM_SIZE)

    state = mem.s32(GAME_STATE)
    if state is None or not 1 <= state <= 0x82:
        sr.speak(t("game_not_started"))
        print(f"[FAIL] Unexpected game state {state}.")
        return 1

    hotkeys = Hotkeys(userdata.keys(), reader.pid, userdata.default_key)
    app = App(mem, txt, sr, hotkeys)
    app.say(t("ready"))
    for name in userdata.unreadable:
        app.say(t("file_problem", file=name), interrupt=False)
    for command, key, default in hotkeys.rejected:
        app.say(t("key_problem", key=key, command=command, default=default),
                interrupt=False)
    print("[OK] Running. Ctrl+C to stop.")
    seen_errors: set[str] = set()
    try:
        while True:
            if not reader.is_connected():
                app.say(t("lost_connection"))
                break
            try:
                app.tick()
            except Exception as error:
                # One bad read must not end the session; show each
                # distinct error once so it can be reported.
                line = f"{type(error).__name__}: {error}"
                if line not in seen_errors:
                    seen_errors.add(line)
                    print("[ERROR]")
                    traceback.print_exc()
            time.sleep(config.POLL_INTERVAL)
    except KeyboardInterrupt:
        print("\nStopped.")

    reader.disconnect()
    sr.shutdown()
    return 0


if __name__ == "__main__":
    code = main()
    if code and getattr(sys, "frozen", False):
        # Started by double click: keep the window so the error can be read.
        input("Press Enter to close.")
    sys.exit(code)
