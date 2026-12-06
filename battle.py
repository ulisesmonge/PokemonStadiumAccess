"""
Battle tracker.

Reads the live battle state of the battle engine (fragment 62) and
turns changes into speech: the game's own messages, HP lost or gained
after each hit, and the move / Pokémon lists when the player opens
them. Also answers the query hotkeys.

Addresses and offsets come from the pret/pokestadium decompilation
(src/fragments/62, src/3D140.h). SIDES holds one pointer per side to a
0xA0C-byte struct; the active Pokémon's battle data sits at +0x68C.
"""

import struct
from dataclasses import dataclass
from typing import Callable, Optional

import party
from n64 import N64Memory
from text import RomText, decode
from userdata import items, t

SIDES = 0x84390010      # void* [2]
MESSAGES = 0x843901A0   # pointer to message state (0x4F4)
FLOW = 0x84390240       # pointer to flow state (0xE0)
TIMER = 0x84390128      # f32 frames left of the battle time limit
TIME_LIMIT = party.GAME_DATA + 0x11EE   # u8 minutes; 0 = no limit, no clock

# Message box type -> offsets of the text slots it shows, top to bottom.
_BOX_SLOTS = {
    0: (0x388, 0x0C8, 0x188), 1: (0x3C8, 0x088, 0x148, 0x208),
    2: (0x088, 0x148, 0x208), 3: (0x088, 0x148, 0x208),
    4: (0x248,), 5: (0x288,), 6: (0x408,), 7: (0x348, 0x2C8),
    9: (0x1C8,), 10: (0x1C8,), 11: (0x088,), 12: (0x088,), 15: (0x088,),
}

_TURN_HOLD = 6        # polls the command menu must stay up before "Your turn"
_BAR_SETTLE = 4      # polls without movement before the bar counts as done
_BAR_STUCK = 40       # ...or this many if it stopped short of the real HP
_BAR_TIMEOUT = 200    # polls to wait for a bar that never moves

_ACTIVE = 0x690         # start of the block read per side
_ACTIVE_LEN = 0x60
# Button names and every other text spoken here are in messages.json.
MOVE_BUTTONS = items("move_buttons")
SWITCH_BUTTONS_6 = items("switch_buttons_6")
SWITCH_BUTTONS_3 = items("switch_buttons_3")

_STAGE_NAMES = items("stat_names")
_VOLATILE = (                # flag byte, mask, message key
    (0, 0x80, "confused"),
    (1, 0x80, "seeded"),
    (1, 0x10, "substitute"),
    (2, 0x01, "badly_poisoned"),
    (2, 0x02, "light_screen"),
    (2, 0x04, "reflect"),
)


@dataclass
class Active:
    species: int
    hp: int
    max_hp: int
    slot: int
    status: int
    level: int
    moves: tuple[int, ...]
    pp: tuple[int, ...]
    flags: tuple[int, int, int]
    stages: tuple[int, ...]
    name: str
    shown_hp: int       # HP as the on-screen bar shows it right now
    shown_status: int   # status condition as the party panel shows it

    @property
    def key(self) -> tuple[int, int]:
        return self.species, self.slot


class Battle:
    def __init__(self, mem: N64Memory, txt: RomText,
                 speak: Callable[[str, bool], None],
                 player_sides: Optional[tuple[int, ...]] = None) -> None:
        self.mem = mem
        self.txt = txt
        self.speak = speak
        self.player_sides = player_sides
        self.active = False
        self._reset()

    def _reset(self) -> None:
        self._last: list[Optional[Active]] = [None, None]
        # Stat stages and volatile flags as of the last message shown,
        # so the status query doesn't reveal a turn before it plays out.
        self._seen: list[Optional[tuple]] = [None, None]
        self._said_hp = [0, 0]      # HP last announced per side
        self._bar_hp = [0, 0]       # bar value seen on the previous poll
        self._still = [0, 0]        # polls the bar has not moved
        self._waiting = [0, 0]      # polls the bar has ignored an HP change
        self._direct = [False, False]   # bar unusable: announce at once
        self._menu = [0, 0]
        self._popup = ["", ""]
        self._message = ""
        self._mode = 0
        self._quit = [-1, -1]
        self._ended = False
        self.last_message = ""

    # -- reading -----------------------------------------------------------

    def _sides(self) -> Optional[tuple[int, int]]:
        a, b = self.mem.ptr(SIDES), self.mem.ptr(SIDES + 4)
        return (a, b) if a and b else None

    def _is_human(self, i: int, side: int) -> bool:
        """Whether side i is played by a person (the game flags COM teams)."""
        if self.player_sides is not None:
            return i in self.player_sides
        entry = self.mem.ptr(side + 0x724)
        flags = self.mem.u8(entry) if entry else None
        return flags is not None and not flags & 2

    def _team(self, side: int) -> list[party.Mon]:
        team = self.mem.ptr(side + 0x724)
        return party.read_team(self.mem, team) if team else []

    def _active(self, side: int) -> Optional[Active]:
        d = self.mem.read(side + _ACTIVE, _ACTIVE_LEN)
        if d is None:
            return None
        species = d[0x07]
        max_hp = int.from_bytes(d[0x24:0x26], "big")
        hp = int.from_bytes(d[0x08:0x0A], "big")
        if not (1 <= species <= 151 and 0 < max_hp < 1000 and hp <= max_hp):
            return None
        slot = d[0x10]
        name = ""
        shown_hp = hp
        shown_status = d[0x11]
        team = self.mem.ptr(side + 0x724)
        mon = self._party_mon(side, team, slot, species) if team else None
        if mon:
            name = mon.nickname
            # The engine settles the whole turn at once; the party
            # copy of HP follows the bar as the hit plays out.
            if mon.hp <= max_hp:
                shown_hp = mon.hp
            shown_status = mon.status
        return Active(
            species=species, hp=hp, max_hp=max_hp, slot=slot,
            status=d[0x11], level=d[0x22],
            moves=tuple(d[0x1B:0x1F]),
            pp=tuple(b & 0x3F for b in d[0x2E:0x32]),
            flags=(d[0x48], d[0x49], d[0x4A]),
            stages=tuple(d[0x58:0x5E]),
            name=name or party.species_name(self.txt, species),
            shown_hp=shown_hp, shown_status=shown_status,
        )

    def _party_mon(self, side: int, team: int, slot: int, species: int):
        """The party entry of the Pokémon in play: by its slot when that
        matches, otherwise the first team member of the same species."""
        current = self.mem.s32(side + 0x65C)
        order = [slot, current if current is not None else -1, 0, 1, 2, 3, 4, 5]
        for n in order:
            if 0 <= n < 6:
                mon = party.read_mon(self.mem, team + party.TEAM_MONS_OFF + n * party.MON_SIZE)
                if mon and mon.species == species:
                    return mon
        return None

    # -- polling -----------------------------------------------------------

    def poll(self) -> bool:
        """Speak whatever changed. Returns True while a battle is running."""
        sides = self._sides()
        if sides is None:
            if self.active:
                self.active = False
                self._reset()
            return False
        self.active = True
        new_message = self._poll_messages()
        choosing = self._flow_mode() == 1
        for i, side in enumerate(sides):
            self._poll_hp(i, side, choosing)
            now = self._last[i]
            seen = self._seen[i]
            if now and (new_message or choosing or seen is None or seen[0] != now.key):
                self._seen[i] = (now.key, now.flags, now.stages)
            if self._is_human(i, side):
                self._poll_menu(i, side)
                self._poll_popup(i, side)
        self._poll_turn()
        self._poll_end()
        return True

    def _say(self, text: str) -> None:
        self.speak(text, False)

    def _poll_messages(self) -> bool:
        """The message box draws a set of 64-byte text slots chosen by
        its box type; byte 0 of a slot is a sound id, text starts at 1."""
        state = self.mem.ptr(MESSAGES)
        data = self.mem.read(state, 0x4F4) if state else None
        if data is None:
            return False
        phase = int.from_bytes(data[0x4C8:0x4CC], "big")
        box = int.from_bytes(data[0x4CC:0x4D0], "big")
        index = int.from_bytes(data[0x4D4:0x4D8], "big")
        text = ""
        # Phase 1 opens the box and 2 holds it; 0 is not drawn yet and 3
        # is a box that already timed out with its text still in memory.
        if phase in (1, 2):
            if box == 13:
                text = self.txt.get(30, 0xA4) or ""
            else:
                slots = (0x448 + (index & 1) * 64,) if box == 8 else _BOX_SLOTS.get(box, ())
                lines = (decode(data[off + 1:off + 64]) for off in slots)
                text = " ".join(line for line in lines if line)
        changed = bool(text) and text != self._message
        if changed:
            self.last_message = text
            self._say(text)
        self._message = text
        return changed

    def _poll_hp(self, i: int, side: int, choosing: bool) -> None:
        """Announce HP changes once the on-screen bar has finished moving,
        so the number is heard when the hit lands, not when it is chosen."""
        now = self._active(side)
        before = self._last[i]
        self._last[i] = now
        if now is None:
            return
        if before and self._direct[i] and now.shown_hp != before.shown_hp:
            self._direct[i] = False     # the bar moves after all
        bar = now.hp if self._direct[i] else now.shown_hp
        if before is None or now.key != before.key:
            self._said_hp[i] = self._bar_hp[i] = bar
            self._still[i] = self._waiting[i] = 0
            return
        if bar != self._bar_hp[i]:
            self._bar_hp[i] = bar
            self._still[i] = 0
        else:
            self._still[i] += 1
        said = self._said_hp[i]
        settled = self._still[i] >= _BAR_SETTLE and (bar == now.hp or self._still[i] >= _BAR_STUCK)
        if bar != said and settled:
            self._waiting[i] = 0
            self._said_hp[i] = bar
            self._say(t("hp_loses" if bar < said else "hp_regains", name=now.name,
                        amount=abs(bar - said), hp=bar, max_hp=now.max_hp))
        elif bar == said and now.hp != said and not choosing:
            # A slow turn (long animations, a paused emulator) is not a
            # dead bar: only time spent back at the command menu counts.
            self._waiting[i] = 0
        elif bar == said and now.hp != said:
            # The bar never followed: stop trusting it for this side.
            self._waiting[i] += 1
            if self._waiting[i] >= _BAR_TIMEOUT:
                self._direct[i] = True
                self._waiting[i] = 0

    def _poll_menu(self, i: int, side: int) -> None:
        state = self.mem.s32(side + 0x664) or 0
        if state != self._menu[i]:
            if state == 1:
                self._say(self.moves(i))
            elif state == 2:
                self._say(self.team(i, buttons=True))
        if state == 4:
            cur = self.mem.u8(side + 0x683) or 0
            if cur != self._quit[i]:
                answer = self.txt.get(30, 0xA2 if cur == 1 else 0xA3)
                self._say(f"{self.txt.get(30, 0xA1)} {answer}")
            self._quit[i] = cur
        else:
            self._quit[i] = -1
        self._menu[i] = state

    def _poll_popup(self, i: int, side: int) -> None:
        shown = self.mem.s32(side + 0x8C4)
        raw = self.mem.read(side + 0x90C, 64) if shown else None
        text = decode(raw) if raw else ""
        if text and text != self._popup[i]:
            self.last_message = text
            self._say(text)
        self._popup[i] = text

    def _flow_mode(self) -> int:
        flow = self.mem.ptr(FLOW)
        return (self.mem.s32(flow + 0x1C) or 0) if flow else 0

    def _poll_turn(self) -> None:
        # The mode flickers to 1 around forced switches: wait until it
        # holds and the message box is gone before calling the turn.
        # A fainted Pokémon still in play means a switch comes first.
        fainted = any(a is not None and a.hp == 0 for a in self._last)
        if self._flow_mode() != 1 or fainted:
            self._mode = 0
        elif not self._message:
            self._mode += 1
            if self._mode == _TURN_HOLD:
                g = self.txt.get
                self._say(t("your_turn", a=g(30, 0x9E), b=g(30, 0x9F), start=g(30, 0xA0)))

    def _poll_end(self) -> None:
        flow = self.mem.ptr(FLOW)
        result = (self.mem.s32(flow + 0x40) or 0) if flow else 0
        if result in (1, 2, 3) and not self._ended:
            sides = self._sides() or (0, 0)
            humans = [i for i in (0, 1) if self._is_human(i, sides[i])]
            if result == 3:
                self._say(t("draw"))
            elif len(humans) == 1:
                self._say(t("you_win" if humans[0] == result - 1 else "you_lose"))
            else:
                self._say(t("player_wins", player=result))
        self._ended = result in (1, 2, 3)

    # -- queries (hotkeys) -------------------------------------------------

    def _side(self, i: int) -> Optional[int]:
        sides = self._sides()
        return sides[i] if sides else None

    def _player(self) -> int:
        sides = self._sides()
        if sides:
            for i in (0, 1):
                if self._is_human(i, sides[i]):
                    return i
        return 0

    def opponent(self) -> str:
        """The rival's Pokémon in play (their team is not on screen)."""
        return self.hp(sides=(1 - self._player(),))

    def hp(self, sides: Optional[tuple[int, ...]] = None) -> str:
        parts = []
        for i in sides or (self._player(), 1 - self._player()):
            side = self._side(i)
            a = self._active(side) if side else None
            if a:
                line = t("hp_line", name=party.label(self.txt, a.name, a.species), level=a.level,
                         hp=a.shown_hp, max_hp=a.max_hp)
                parts.append(line if i == self._player() else t("opponent", text=line))
        clock = self._clock() if sides is None else ""
        if clock and parts:
            parts.append(clock)
        return ". ".join(parts) or t("no_hp_data")

    def _clock(self) -> str:
        """Time left, when the battle has a time limit and shows its clock."""
        raw = self.mem.read(TIMER, 4)
        if not raw or not self.mem.u8(TIME_LIMIT):
            return ""
        seconds = int(struct.unpack(">f", raw)[0] / 30)
        if not 0 <= seconds <= 99 * 60:
            return ""
        return t("time_left", minutes=seconds // 60, seconds=seconds % 60)

    def status(self) -> str:
        parts = []
        for i in (self._player(), 1 - self._player()):
            side = self._side(i)
            a = self._active(side) if side else None
            if not a:
                continue
            seen = self._seen[i]
            flags, stages = seen[1:] if seen and seen[0] == a.key else (a.flags, a.stages)
            bits = [self._condition(a.shown_status, a.shown_hp == 0)]
            bits += [t(key) for idx, mask, key in _VOLATILE if flags[idx] & mask]
            for stage, name in zip(stages, _STAGE_NAMES):
                if 1 <= stage <= 13 and stage != 7:
                    bits.append(t("stat_change", stat=name, change=stage - 7))
            bits = [b for b in bits if b] or [t("no_status_changes")]
            line = t("status_line", name=a.name, changes=", ".join(bits))
            parts.append(line if i == self._player() else t("opponent", text=line))
        return ". ".join(parts) or t("no_status_data")

    def _condition(self, status: int, fainted: bool) -> str:
        """Status condition in the game's words; empty when healthy (the
        game's own word for that, "OK", reads as if it were about HP)."""
        if not fainted and not status & 0x7F:
            return ""
        return party.status_name(self.txt, status, fainted=fainted)

    def moves(self, i: Optional[int] = None) -> str:
        side = self._side(self._player() if i is None else i)
        a = self._active(side) if side else None
        if not a:
            return t("no_move_data")
        # The menu greys out a move that cannot be chosen (no PP, disabled).
        blocked = self.mem.read(side + 0x715, 4) or bytes(4)
        parts = []
        for n, move in enumerate(a.moves):
            if not move:
                continue
            line = t("move_line", button=MOVE_BUTTONS[n],
                     move=party.move_name(self.txt, move),
                     type=party.move_type(self.txt, move), pp=a.pp[n])
            parts.append(t("move_unavailable", text=line) if blocked[n] == 1 else line)
        return ". ".join(parts)

    def team(self, i: Optional[int] = None, buttons: bool = True) -> str:
        i = self._player() if i is None else i
        side = self._side(i)
        mons = self._team(side) if side else []
        if not mons:
            return t("no_team_data")
        names = SWITCH_BUTTONS_3 if len(mons) <= 3 else SWITCH_BUTTONS_6
        parts = []
        for n, mon in enumerate(mons):
            hp = mon.hp
            state = self._condition(mon.status, hp == 0)
            line = t("team_line", name=party.mon_label(self.txt, mon),
                     level=mon.level, hp=hp, max_hp=mon.max_hp) + (f", {state}" if state else "")
            if buttons and n < len(names):
                line = t("button_prefix", button=names[n], text=line)
            parts.append(line)
        return ". ".join(parts)
