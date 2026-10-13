"""
Audit Logger - handles structured tracing, execution logs, and capability history.
"""
import os
import json
import logging
import datetime
from src.config.settings import PERSIST_DIR
from src.config import settings

logger = logging.getLogger(__name__)

SENSITIVE_PARAMETER_KEYS = {"cmd", "text", "note", "query", "content", "password", "token", "secret"}
SENSITIVE_CAPABILITIES = {
    "type_text",
    "take_note",
    "read_notes",
    "clear_notes",
    "web_search",
    "web_browse",
    "fallback",
    "answer_knowledge",
    "translate_text",
}


class AuditLogger:
    def __init__(self):
        self.log_dir = os.path.join(PERSIST_DIR, "logs")
        self.audit_log_path = os.path.join(self.log_dir, "audit.jsonl")
        self.fallback_audit_log_path = os.path.join(PERSIST_DIR, ".tmp", "audit.jsonl")
        self._write_warning_emitted = False
        os.makedirs(self.log_dir, exist_ok=True)

    def log_decision(self, step_id: str, action: str, status: str, metadata: dict = None):
        """Logs a planner or gatekeeper decision to the audit log."""
        if not getattr(settings, "AUDIT_ENABLED", True):
            return
        entry = {
            "timestamp": datetime.datetime.now().isoformat(),
            "type": "decision",
            "step_id": step_id,
            "action": action,
            "status": status,
            "metadata": metadata or {}
        }
        self._write_entry(entry)

    def log_usage(self, capability_name: str, parameters: dict, success: bool, error: str = None):
        """Logs a capability invocation event."""
        if not getattr(settings, "AUDIT_ENABLED", True):
            return
        entry = {
            "timestamp": datetime.datetime.now().isoformat(),
            "type": "usage",
            "capability": capability_name,
            "parameters": self._redact_parameters(capability_name, parameters),
            "success": success,
            "error": error
        }
        self._write_entry(entry)

    def get_recent_logs(self, limit: int = 10) -> list:
        """Retrieves the last N records from the structured JSONL log file."""
        entries = []
        if os.path.exists(self.audit_log_path):
            try:
                with open(self.audit_log_path, "r", encoding="utf-8") as f:
                    lines = f.readlines()
                    for line in lines[-limit:]:
                        line_str = line.strip()
                        if line_str:
                            entries.append(json.loads(line_str))
            except Exception as e:
                logger.error(f"Failed to read audit logs: {e}")
        return entries

    def clear_logs(self):
        cleared = False
        for path in [self.audit_log_path, self.fallback_audit_log_path]:
            try:
                if os.path.exists(path):
                    open(path, "w", encoding="utf-8").close()
                    cleared = True
            except Exception as e:
                logger.warning(f"Failed to clear audit logs at {path}: {e}")
        return cleared

    def _write_entry(self, entry: dict):
        for path in [self.audit_log_path, self.fallback_audit_log_path]:
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry) + "\n")
                if path != self.audit_log_path and not self._write_warning_emitted:
                    logger.warning("Audit log unavailable at %s; using %s.", self.audit_log_path, path)
                    self._write_warning_emitted = True
                return
            except Exception as e:
                if path == self.fallback_audit_log_path:
                    logger.error(f"Failed to write audit entry: {e}")

    def _redact_parameters(self, capability_name: str, parameters: dict) -> dict:
        if not getattr(settings, "AUDIT_REDACT_COMMANDS", True):
            return dict(parameters or {})

        redacted = {}
        for key, value in (parameters or {}).items():
            if capability_name in SENSITIVE_CAPABILITIES or key.lower() in SENSITIVE_PARAMETER_KEYS:
                redacted[key] = "[redacted]"
            else:
                redacted[key] = value
        return redacted
