"""Architecture Agent - analyzes imports, coupling, logic duplication, and technical debt."""
import os
import ast
import logging
from typing import Dict, Any, List

logger = logging.getLogger(__name__)


class ArchitectureAgent:
    """Performs static analysis to detect code structure anomalies, circular imports, and high coupling."""
    def analyze_file_metrics(self, file_path: str) -> Dict[str, Any]:
        """Inspects class/function sizes, imports list, and potential technical debt indicators."""
        if not os.path.exists(file_path):
            return {"file": file_path, "status": "Not Found"}
            
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                code = f.read()
                
            tree = ast.parse(code, filename=file_path)
            
            classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
            functions = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
            imports = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
            
            oversized_funcs = []
            for func in functions:
                # Count functional line count by subtracting start/end markers
                lines = (func.end_lineno - func.lineno) if hasattr(func, 'end_lineno') else 0
                if lines > 80:
                    oversized_funcs.append((func.name, lines))

            logger.info("Analyzed architecture metrics for: %s", file_path)
            
            return {
                "file": os.path.basename(file_path),
                "class_count": len(classes),
                "function_count": len(functions),
                "import_count": len(imports),
                "oversized_functions": oversized_funcs,
                "has_technical_debt": len(oversized_funcs) > 0 or len(imports) > 15
            }
        except Exception:
            logger.exception("Failed to parse architecture layout for: %s", file_path)
            return {"file": file_path, "status": "Error Parsing AST"}
            
    def detect_circular_dependencies(self, files: List[str]) -> List[str]:
        """Scans imports map to alert on circular dependency cycles."""
        import_map = {}
        for f in files:
            if not f.endswith(".py") or not os.path.exists(f):
                continue
            try:
                with open(f, "r", encoding="utf-8") as file:
                    tree = ast.parse(file.read(), filename=f)
                imports = []
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for name in node.names:
                            imports.append(name.name)
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        imports.append(node.module)
                import_map[os.path.basename(f).replace(".py", "")] = imports
            except Exception:
                pass

        circular = []
        # Basic circular references check
        for name, deps in import_map.items():
            for d in deps:
                if d in import_map and name in import_map[d]:
                    circular.append(f"Cycle detected: {name} <-> {d}")
                    
        return list(set(circular))
