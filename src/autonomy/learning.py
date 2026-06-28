"""Learning System - analyzes successful/failed repairs, user corrections, and optimizes coding patterns."""
import time
import logging
from typing import Dict, List, Any
from src.autonomy.memory import CognitiveMemory

logger = logging.getLogger(__name__)


class LearningSystem:
    """Extracts lessons from historic improvements, benchmarks, and corrections to optimize cognitive tasks."""
    def __init__(self, memory: CognitiveMemory):
        self.memory = memory

    def learn_from_experience(self) -> Dict[str, Any]:
        """Analyzes historical database records to compile high-confidence coding patterns and avoid errors."""
        fixes = self.memory.recall_layer("development", limit=50)
        failures = [f for f in fixes if f["key"].startswith("failed_fix")]
        successes = [s for s in fixes if s["key"].startswith("imp") or s["key"].startswith("fix")]
        
        learned_rules = []
        for fail in failures:
            problem = fail["value"].get("problem", "")
            error = fail["value"].get("error", "")
            learned_rules.append(f"Avoid solution strategies that caused: {error} when solving: {problem}")

        logger.info("Compiled learning profiles. Success count: %d, Failures: %d", len(successes), len(failures))
        
        return {
            "success_rate": len(successes) / max(1, len(successes) + len(failures)),
            "learned_rules": learned_rules[:10],
            "total_samples": len(fixes)
        }

    def record_learning(self, key: str, pattern_desc: str, success: bool):
        """Saves a learned behavioral or coding pattern directly into Episodic/Procedural memory."""
        self.memory.memorize(
            layer="procedural" if success else "episodic",
            key=key,
            value={
                "pattern": pattern_desc,
                "success": success,
                "timestamp": time.time()
            }
        )
