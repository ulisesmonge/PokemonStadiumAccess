"""
Pokémon Stadium Access — speaks menus and battles through the screen reader.

Connects to Project64, then polls the game: the highlighted menu option,
battle messages, HP changes, and the query hotkeys (see config.HOTKEYS).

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
from battle import Battle
from hotkeys import Hotkeys
from memory_reader import MemoryReader
from n64 import N64Memory
from screen_reader import ScreenReader

__version__ = "0.1"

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
            if focus != self._focus and focus[1]:
                self.say(focus[1])
            self._focus = focus
        for command in self.hotkeys.poll():
            self._command(command, in_battle)

    def _command(self, command: str, in_battle: bool) -> None:
        if command == "repeat":
            self.say(self.last_spoken)
        elif in_battle:
            self.say(getattr(self.battle, command)())
        elif command == "team":
            self.say(menus.order_select_help(self.mem, self.txt)
                     or "No team data.")
        elif command == "moves" and menus.focused_mon:
            mon = menus.focused_mon
            self.say(f"{party.mon_name(self.txt, mon)}: {menus.mon_moves(self.txt, mon)}")
        elif command == "moves":
            self.say(menus.order_select_moves(self.mem, self.txt)
                     or "No Pokémon selected.")
        else:
            self.say("Only available in battle.")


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
        sr.speak("Pokémon Stadium has not started yet.")
        print(f"[FAIL] Unexpected game state {state}.")
        return 1

    app = App(mem, txt, sr, Hotkeys(config.HOTKEYS, reader.pid))
    app.say("Pokémon Stadium Access ready.")
    print("[OK] Running. Ctrl+C to stop.")
    seen_errors: set[str] = set()
    try:
        while True:
            if not reader.is_connected():
                app.say("Lost connection to Project 64.")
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
