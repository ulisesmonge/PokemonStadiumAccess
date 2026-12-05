"""
Which menu screen is up, and what is highlighted on it.
"""

import traceback
from typing import Callable, Optional

import lab
import lab_gallery
import lab_pc
import menus
import menus_extra as extra
import menus_more as more
from n64 import N64Memory
from text import RomText

Reader = Callable[[N64Memory, RomText], Optional[str]]

# Deepest screens first: a child fragment can be loaded on top of its parent.
READERS: tuple[tuple[str, Reader], ...] = (
    ("pikachu_surf", more.pikachu_surf),
    ("controller_message", extra.controller_message),
    ("prize", extra.prize),
    ("credits", extra.credits),
    ("kids_game", extra.kids_game),
    ("post_battle_save", more.post_battle_save),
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
    ("pak_error", more.pak_error),
    ("pak_select", more.pak_select),
    *lab_gallery.READERS,
    ("pokedex", lab.pokedex),
    *lab_pc.READERS,
    ("pc_menu", lab.pc_menu),
    ("lab_hub", lab.hub),
    ("gallery", extra.gallery),
    ("kids_club", extra.kids_club),
    ("victory_palace", extra.victory_palace),
    ("pak_check", more.pak_check),
    ("menu_select_delete", more.menu_select_delete),
    ("menu_select_suspend", more.menu_select_suspend),
    ("menu_select_message", more.menu_select_message),
    ("menu_select", more.menu_select),
    ("area_select", menus.area_select),
    ("title", extra.title),
)

# What a screen shows besides its cursor, said once each time it opens.
INTROS: dict[str, Callable[[N64Memory, RomText], str]] = {
    "order_select": menus.order_select_intro,
    **more.INTROS,
}


_failed: set[str] = set()


def current_focus(mem: N64Memory, txt: RomText) -> tuple[Optional[str], Optional[str]]:
    """(screen name, focus text) of the first loaded screen, or (None, None)."""
    for name, reader in READERS:
        try:
            text = reader(mem, txt)
        except Exception:
            # One reader that trips must not silence the screens below
            # it; show its error once so it can be reported.
            if name not in _failed:
                _failed.add(name)
                print(f"[ERROR] screen reader {name}")
                traceback.print_exc()
            continue
        if text is not None:
            return name, text
    return None, None
