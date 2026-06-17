import os
import logging
import psutil
import datetime

logger = logging.getLogger(__name__)


class ContextManager:
    def __init__(self):
        self.session_type = "personal"  # personal, professional
        self.variables = {}
        self.active_goal = None
        self.turn_history = []  # list of {"timestamp": ..., "role": "user"|"assistant", "text": ...}
        self.active_window = {"pid": 0, "name": "unknown"}
        self._update_window_context()

    def get_active_window(self) -> dict:
        """Retrieves active window metrics (process name, PID)."""
        self._update_window_context()
        return self.active_window

    def _update_window_context(self):
        """Internal helper to retrieve current foreground window info."""
        if os.name == 'nt':
            try:
                import ctypes
                hwnd = ctypes.windll.user32.GetForegroundWindow()
                pid = ctypes.c_ulong()
                ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value:
                    proc = psutil.Process(pid.value)
                    self.active_window["pid"] = pid.value
                    self.active_window["name"] = proc.name().lower()
            except Exception as e:
                logger.warning(f"Could not retrieve active window info: {e}")

    def add_turn(self, role: str, text: str):
        """Records a conversation turn to history."""
        self.turn_history.append({
            "timestamp": datetime.datetime.now().isoformat(),
            "role": role,
            "text": text
        })
        # Keep history capped at 50 turns to avoid memory leak
        if len(self.turn_history) > 50:
            self.turn_history.pop(0)
        logger.info(f"Recorded conversation turn: [{role}] {text[:50]}")

    def set_session(self, session_type: str):
        """Sets the isolation context boundary."""
        if session_type in ["personal", "professional"]:
            self.session_type = session_type
            logger.info(f"Context session changed to: {session_type}")

    def update_variable(self, key: str, value):
        self.variables[key] = value
        logger.info(f"Context variable updated: {key} = {value}")

    def get_variable(self, key: str, default=None):
        return self.variables.get(key, default)

    def is_session_allowed(self, allowed_sessions: list) -> bool:
        """Checks if current session type is in the list of allowed sessions for a capability."""
        if not allowed_sessions:
            return True
        return self.session_type in allowed_sessions

    def clear(self):
        self.variables.clear()
        self.active_goal = None
        self.turn_history.clear()
        logger.info("Context cleared.")
