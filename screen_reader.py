"""
Screen reader output via accessible_output2 (NVDA / JAWS / SAPI auto-detect).
Falls back to console printing when no screen reader is available.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

try:
    import accessible_output2.outputs.auto as _ao2_auto
    _AO2_AVAILABLE = True
except ImportError:
    _ao2_auto = None
    _AO2_AVAILABLE = False
    logger.warning(
        "accessible_output2 not installed — using console output. "
        "Install with: pip install accessible_output2"
    )


class ScreenReader:
    def __init__(self) -> None:
        self._output: Optional[object] = None
        self._last_spoken: str = ""
        self.active: bool = False

    def initialize(self) -> bool:
        if not _AO2_AVAILABLE:
            return False
        try:
            self._output = _ao2_auto.Auto()
            self.active = True
            logger.info("accessible_output2 initialized")
            return True
        except Exception as e:
            logger.error(f"Could not initialize accessible_output2: {e}")
            self.active = False
            return False

    def speak(self, text: str, interrupt: bool = True) -> None:
        text = (text or "").strip()
        if not text:
            return
        if self.active and self._output is not None:
            try:
                self._output.speak(text, interrupt=interrupt)
                self._last_spoken = text
                return
            except Exception as e:
                logger.error(f"speak() failed, falling back to console: {e}")
        print(f"[SR] {text}")
        self._last_spoken = text

    def shutdown(self) -> None:
        self._output = None
        self.active = False
