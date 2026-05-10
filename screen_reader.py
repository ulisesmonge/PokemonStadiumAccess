"""
Screen Reader integration module for Pokémon Stadium Access.

Uses accessible_output2 to communicate with the active screen reader
(NVDA, JAWS, etc.). This library auto-detects the running screen reader
and provides a unified interface.

Note: cytolk is not compatible with Python 3.14, so we use 
accessible_output2 which works well and is widely used in the
blind gaming community.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Track whether accessible_output2 is available
_ao2_available = False
_output = None

try:
    import accessible_output2.outputs.auto
    _ao2_available = True
except ImportError:
    logger.warning(
        "accessible_output2 not installed. Screen reader output will be disabled. "
        "Install with: pip install accessible_output2"
    )


class ScreenReader:
    """
    Manages communication with the system's screen reader.
    
    Uses accessible_output2 which automatically detects and communicates
    with NVDA, JAWS, SAPI, and other screen readers.
    
    Provides methods to speak text, silence speech, and check
    screen reader availability.
    """
    
    def __init__(self):
        self.active = False
        self._last_spoken = ""
        self._output = None
    
    def initialize(self) -> bool:
        """
        Initialize accessible_output2 and detect the active screen reader.
        
        Returns:
            True if initialization succeeded
        """
        if not _ao2_available:
            logger.warning("accessible_output2 not available — using console output only")
            self.active = False
            return False
        
        try:
            self._output = accessible_output2.outputs.auto.Auto()
            self.active = True
            logger.info("accessible_output2 initialized successfully")
            logger.info("Screen reader output is ready (auto-detects NVDA, JAWS, SAPI)")
            return True
                
        except Exception as e:
            logger.error(f"Error initializing accessible_output2: {e}")
            self.active = False
            return False
    
    def speak(self, text: str, interrupt: bool = True) -> None:
        """
        Send text to the screen reader.
        
        Args:
            text: Text to speak
            interrupt: If True, interrupt any current speech
        """
        if not text or not text.strip():
            return
        
        text = text.strip()
        
        # Always print to console for debugging
        logger.debug(f"[SPEAK] {text}")
        
        if self.active and self._output:
            try:
                self._output.speak(text, interrupt=interrupt)
                self._last_spoken = text
            except Exception as e:
                logger.error(f"Error speaking text: {e}")
                # Fall back to console
                print(f"[SR] {text}")
        else:
            # Console fallback
            print(f"[SR] {text}")
            self._last_spoken = text
    
    def silence(self) -> None:
        """Stop any current speech."""
        if self.active and self._output:
            try:
                self._output.silence()
            except Exception as e:
                logger.debug(f"Error silencing: {e}")
    
    def speak_if_changed(self, text: str, interrupt: bool = True) -> bool:
        """
        Only speak if the text is different from the last spoken text.
        Useful for polling loops where the same text might be read repeatedly.
        
        Args:
            text: Text to speak
            interrupt: If True, interrupt current speech
            
        Returns:
            True if text was spoken (was different from last)
        """
        if not text or not text.strip():
            return False
        
        text = text.strip()
        if text != self._last_spoken:
            self.speak(text, interrupt=interrupt)
            return True
        return False
    
    def reset_last_spoken(self) -> None:
        """Reset the last spoken text tracker."""
        self._last_spoken = ""
    
    def shutdown(self) -> None:
        """Clean up resources."""
        self._output = None
        self.active = False
        logger.info("Screen reader module shut down")
