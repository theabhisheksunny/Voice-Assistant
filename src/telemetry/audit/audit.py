"""
Audit Logger - handles structured tracing, execution logs, and capability history.
"""
import os
import json
import logging
import datetime

logger = logging.getLogger(__name__)


class AuditLogger:
    def __init__(self):
        self.log_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "logs")
        self.audit_log_path = os.path.join(self.log_dir, "audit.jsonl")
        os.makedirs(self.log_dir, exist_ok=True)

    def log_decision(self, step_id: str, action: str, status: str, metadata: dict = None):
        """Logs a planner or gatekeeper decision to the audit log."""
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
        entry = {
            "timestamp": datetime.datetime.now().isoformat(),
            "type": "usage",
            "capability": capability_name,
            "parameters": parameters,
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

    def _write_entry(self, entry: dict):
        try:
            with open(self.audit_log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as e:
            logger.error(f"Failed to write audit entry: {e}")
            print(f"[AUDIT ERROR] {e}")
