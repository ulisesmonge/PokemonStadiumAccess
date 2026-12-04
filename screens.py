"""
Which menu screen is up, and what is highlighted on it.
"""

from typing import Callable, Optional

import lab
import menus
import menus_extra as extra
from n64 import N64Memory
from text import RomText

Reader = Callable[[N64Memory, RomText], Optional[str]]

# Deepest screens first: a child fragment can be loaded on top of its parent.
READERS: tuple[tuple[str, Reader], ...] = (
    ("kids_game", extra.kids_game),
    ("post_battle", extra.post_battle),
    ("rules", extra.rules),
    ("order_select", menus.order_select),
    ("team_select", menus.team_select),
    ("battle_submenu", menus.battle_submenu),
    ("round_select", menus.round_select),
    ("cup_select", menus.cup_select),
    ("free_battle", menus.free_battle),
    ("gym_castle", menus.gym_castle),
    ("event_battle", menus.event_battle),
    ("options", menus.options),
    ("pak_error", extra.pak_error),
    ("pak_select", extra.pak_select),
    ("pokedex", lab.pokedex),
    ("pc_menu", lab.pc_menu),
    ("lab_hub", lab.hub),
    ("gallery", extra.gallery),
    ("kids_club", extra.kids_club),
    ("victory_palace", extra.victory_palace),
    ("menu_select_message", extra.menu_select_message),
    ("menu_select", menus.menu_select),
    ("area_select", menus.area_select),
    ("title", extra.title),
)


def current_focus(mem: N64Memory, txt: RomText) -> tuple[Optional[str], Optional[str]]:
    """(screen name, focus text) of the first loaded screen, or (None, None)."""
    for name, reader in READERS:
        text = reader(mem, txt)
        if text is not None:
            return name, text
    return None, None
