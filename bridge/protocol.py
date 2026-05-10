"""
Wire protocol between BizHawk Lua and the Python daemon.

A single UDP datagram per event. Body is UTF-8 JSON with:
    type:    short string identifying the event kind
    text:    (optional) text to speak literally
    payload: (optional) free-form data for typed events

Keep this file in sync with `lua/stadium_access.lua`.
"""

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 27800

EVENT_HELLO = "hello"
EVENT_SPEAK = "speak"
