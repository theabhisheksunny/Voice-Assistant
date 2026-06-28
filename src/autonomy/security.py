"""Security Engine - scans codebase for secrets, keys, and permission violations."""
import os
import re
import logging
from typing import Dict, Any, List

logger = logging.getLogger(__name__)


class SecurityEngine:
    """Scans code files to flag plain-text passwords, private keys, or API tokens."""
    def __init__(self):
        # Match typical key formats like api_key = "xxx" or private keys
        self.secret_patterns = [
            re.compile(r"(api[_-]key|secret|password|passwd|token)\s*=\s*['\"][a-zA-Z0-9_\-\+]{16,}['\"]", re.IGNORECASE),
            re.compile(r"-----BEGIN\s+(RSA\s+)?PRIVATE\s+KEY-----", re.IGNORECASE)
        ]

    def scan_file(self, file_path: str) -> List[Dict[str, Any]]:
        """Audits file lines to check for secrets leaks."""
        violations = []
        if not os.path.exists(file_path):
            return violations
            
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                for idx, line in enumerate(f, 1):
                    for pat in self.secret_patterns:
                        if pat.search(line):
                            violations.append({
                                "file": os.path.basename(file_path),
                                "line_number": idx,
                                "issue": "Possible hardcoded API key, token, or private key detected."
                            })
        except Exception:
            logger.exception("Failed to scan file for security checks: %s", file_path)
            
        return violations
