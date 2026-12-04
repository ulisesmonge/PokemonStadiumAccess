"""
Keyboard polling for query commands (HP, status, moves...).

Uses GetAsyncKeyState so no extra dependency and no global hook. Keys
only count while the Project64 window is in the foreground, so typing
elsewhere never triggers speech.
"""

import ctypes
from ctypes import wintypes

_user32 = ctypes.windll.user32
_user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
_user32.GetAsyncKeyState.restype = ctypes.c_short
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]

_NAMED = {f"F{i}": 0x6F + i for i in range(1, 13)}


def _vk(key: str) -> int:
    key = key.upper()
    if key in _NAMED:
        return _NAMED[key]
    if len(key) == 1 and (key.isalnum()):
        return ord(key)
    raise ValueError(f"Unsupported key: {key}")


class Hotkeys:
    def __init__(self, bindings: dict[str, str], pid: int | None) -> None:
        """bindings: command name -> key ("H", "F9", ...)."""
        self._keys = {cmd: _vk(key) for cmd, key in bindings.items()}
        self._down = {cmd: False for cmd in bindings}
        self._pid = pid

    def _focused(self) -> bool:
        if self._pid is None:
            return True
        hwnd = _user32.GetForegroundWindow()
        if not hwnd:
            return False
        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value == self._pid

    def poll(self) -> list[str]:
        """Commands whose key went down since the last poll."""
        focused = self._focused()
        fired = []
        for cmd, vk in self._keys.items():
            down = bool(_user32.GetAsyncKeyState(vk) & 0x8000) and focused
            if down and not self._down[cmd]:
                fired.append(cmd)
            self._down[cmd] = down
        return fired
