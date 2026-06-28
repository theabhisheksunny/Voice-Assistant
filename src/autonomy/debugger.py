"""Debugger Agent - performs root-cause analysis on tracebacks and exceptions."""
import logging
from typing import Dict, Any, List

logger = logging.getLogger(__name__)


class DebuggerAgent:
    """Analyzes runtime stack traces and tracebacks to formulate repair candidates."""
    def diagnose_failure(self, traceback_text: str) -> Dict[str, Any]:
        """Performs parser inspection on tracebacks to identify target files and line offsets."""
        logger.warning("Diagnosing crash/traceback failure.")
        
        target_file = None
        target_line = None
        error_message = ""
        
        # Analyze python stack trace lines
        lines = traceback_text.splitlines()
        for line in reversed(lines):
            if 'File "' in line and ", line " in line:
                try:
                    parts = line.split(",")
                    file_part = parts[0].split('File "')[1].replace('"', "").strip()
                    line_part = int(parts[1].split("line ")[1].strip())
                    target_file = file_part
                    target_line = line_part
                    break
                except Exception:
                    pass
                    
        if lines:
            error_message = lines[-1]

        strategies = [
            f"Fix syntax offset or variable initialization inside: {target_file} near line {target_line}" if target_file else "Review overall call parameters",
            "Introduce try-catch block wrapping high-risk API operations"
        ]

        return {
            "root_cause": error_message or "Unknown exception",
            "file": target_file,
            "line": target_line,
            "repair_strategies": strategies
        }
