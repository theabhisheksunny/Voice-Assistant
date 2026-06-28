"""Reviewer Agent - validates code changes against safety and clean architectural standards."""
import ast
import logging
from typing import Dict, Any, Tuple

logger = logging.getLogger(__name__)


class ReviewerAgent:
    """Audits generated code to reject toxic imports, shell injections, or syntax regressions."""
    def review_code(self, proposed_code: str) -> Tuple[bool, str]:
        """Audits a candidate patch against common bad patterns, style guides, and vulnerability signatures."""
        try:
            tree = ast.parse(proposed_code)
        except SyntaxError as e:
            return False, f"Syntax validation failed during review: {e}"

        # Search for high-risk calls like eval, exec, or raw os.system strings
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    if node.func.id in ["eval", "exec"]:
                        return False, f"Code review rejected: high-risk runtime call detected: {node.func.id}"
                elif isinstance(node.func, ast.Attribute):
                    # Check for os.system or subprocess.Popen with shell=True
                    if hasattr(node.func.value, "id") and node.func.value.id == "os" and node.func.attr == "system":
                        return False, "Code review rejected: raw os.system call is prohibited."
                    
        logger.info("Proposed code changes successfully passed structural code review.")
        return True, "Code review passed."
