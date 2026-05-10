"""
Pokémon Stadium Access — daemon.

Listens on UDP for events from the BizHawk Lua script and routes them to
the active screen reader (NVDA, JAWS, SAPI) via accessible_output2.

Run:
    python -m bridge.daemon
"""

import argparse
import json
import logging
import signal
import socket
import sys

from bridge import protocol
from bridge.screen_reader import ScreenReader

logger = logging.getLogger("stadium_access.daemon")


def serve(host: str, port: int) -> None:
    sr = ScreenReader()
    if sr.initialize():
        print(f"[OK] Screen reader detected (NVDA/JAWS/SAPI auto)")
    else:
        print("[!!] No screen reader detected — using console output")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((host, port))
    print(f"[OK] Listening on udp://{host}:{port}")
    print("Press Ctrl+C to stop.\n")

    def handle_sigint(_sig, _frame):
        print("\nShutting down.")
        sock.close()
        sr.shutdown()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_sigint)

    while True:
        try:
            data, _addr = sock.recvfrom(4096)
        except OSError:
            break

        try:
            msg = json.loads(data.decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            logger.warning("Discarding malformed datagram: %r", data[:80])
            continue

        kind = msg.get("type")
        if kind == protocol.EVENT_HELLO:
            print(f"[hello] {msg.get('text', '')}")
            sr.speak(msg.get("text") or "Bridge connected")
        elif kind == protocol.EVENT_SPEAK:
            text = msg.get("text", "")
            if text:
                sr.speak(text)
        else:
            logger.debug("Ignoring unknown event type: %r", kind)


def main() -> None:
    parser = argparse.ArgumentParser(description="Pokémon Stadium Access daemon")
    parser.add_argument("--host", default=protocol.DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=protocol.DEFAULT_PORT)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    serve(args.host, args.port)


if __name__ == "__main__":
    main()
