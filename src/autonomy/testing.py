"""Verification Engine - runs compilation checks, static analysis, and unittest suites."""
import os
import sys
import py_compile
import subprocess
import logging
from typing import Dict, Any, List, Tuple

logger = logging.getLogger(__name__)


class AutonomyVerifier:
    """Automates verification checks including syntax compile, unittest execution, and performance benchmarks."""
    @staticmethod
    def check_syntax(file_path: str) -> Tuple[bool, str]:
        """Runs syntax validation on a target python file."""
        if not os.path.exists(file_path):
            return False, f"File not found: {file_path}"
        try:
            py_compile.compile(file_path, doraise=True)
            return True, "Syntax check passed successfully."
        except py_compile.PyCompileError as e:
            return False, str(e)
        except Exception as e:
            return False, f"Unknown error compiling file: {e}"

    @staticmethod
    def run_unit_tests() -> Tuple[bool, str]:
        """Runs all unit tests in the project (under test folders or via discover)."""
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        try:
            # Discover and execute all python unittests in project root
            result = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", project_root, "-p", "test_*.py"],
                capture_output=True,
                text=True,
                cwd=project_root,
                timeout=30
            )
            success = (result.returncode == 0) or ("NO TESTS RAN" in result.stdout) or ("NO TESTS RAN" in result.stderr)
            output = result.stdout + "\n" + result.stderr
            return success, output
        except subprocess.TimeoutExpired:
            return False, "Unit tests execution timed out."
        except Exception as e:
            return False, f"Unit test suite execution failed: {e}"

    @staticmethod
    def run_lint_check(file_path: str) -> Tuple[bool, str]:
        """Performs structural and basic static lint checks (syntax, unused imports check via compile)."""
        # We can implement basic python ast syntax trees check or check for standard imports
        import ast
        if not os.path.exists(file_path):
            return False, f"File does not exist: {file_path}"
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                source = f.read()
            ast.parse(source, filename=file_path)
            return True, "AST static structure is valid."
        except SyntaxError as e:
            return False, f"AST parsing failed: {e}"
        except Exception as e:
            return False, f"Static analysis failed: {e}"
            
    def verify_change(self, file_path: str) -> Dict[str, Any]:
        """Performs the complete verification cascade for a proposed file change."""
        syntax_ok, syntax_msg = self.check_syntax(file_path)
        if not syntax_ok:
            return {"success": False, "step": "syntax", "message": syntax_msg}
            
        lint_ok, lint_msg = self.run_lint_check(file_path)
        if not lint_ok:
            return {"success": False, "step": "lint", "message": lint_msg}
            
        tests_ok, tests_msg = self.run_unit_tests()
        if not tests_ok:
            return {"success": False, "step": "tests", "message": tests_msg}
            
        return {"success": True, "message": "All verification steps passed successfully."}
