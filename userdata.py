"""
Files the player can edit: keys.json (query keys) and messages.json
(everything the mod says in its own words).

The copies next to the program are the ones read. A built executable
also carries the originals inside, so a missing entry, a broken file or
a text whose {placeholders} don't fit falls back to the original
instead of stopping the mod.
"""

import json
import os
import sys

_FROZEN = getattr(sys, "frozen", False)
_HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(os.path.abspath(sys.executable)) if _FROZEN else _HERE
_BUNDLED_DIR = getattr(sys, "_MEIPASS", _HERE)

unreadable: list[str] = []   # names of files that could not be read


def _read(folder: str, name: str) -> dict:
    path = os.path.join(folder, name)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("not an object")
        return data
    except (OSError, ValueError):
        if name not in unreadable:
            unreadable.append(name)
        return {}


def _load(name: str) -> tuple[dict, dict]:
    """(original values, values in use)."""
    original = _read(_BUNDLED_DIR, name)
    mine = _read(APP_DIR, name) if APP_DIR != _BUNDLED_DIR else {}
    return original, {**original, **mine}


_default_messages, _messages = _load("messages.json")
_default_keys, _keys = _load("keys.json")


def t(key: str, **values) -> str:
    """The mod's text for key, with its {placeholders} filled in."""
    for source in (_messages, _default_messages):
        template = source.get(key)
        if isinstance(template, str):
            try:
                return template.format(**values)
            except (KeyError, IndexError, ValueError):
                continue
    return key


def items(key: str) -> tuple[str, ...]:
    """A list of texts (button names...); the original if the length differs."""
    default = _default_messages.get(key, [])
    mine = _messages.get(key)
    if (isinstance(mine, list) and len(mine) == len(default)
            and all(isinstance(s, str) for s in mine)):
        return tuple(mine)
    return tuple(default)


def keys() -> dict[str, str]:
    """Command -> key name, as written in keys.json."""
    return {cmd: str(key) for cmd, key in _keys.items() if cmd in _default_keys}


def default_key(command: str) -> str:
    return str(_default_keys.get(command, ""))
