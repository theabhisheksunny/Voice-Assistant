"""Benchmarking Engine - tracks execution performance benchmarks and flags regressions."""
import time
import logging
from typing import Dict, Any, List
from src.autonomy.memory import CognitiveMemory

logger = logging.getLogger(__name__)


class BenchmarkEngine:
    """Runs code performance tests, tracks benchmark history, and detects performance regressions."""
    def __init__(self, memory: CognitiveMemory):
        self.memory = memory
        self.regression_threshold = 1.25  # 25% increase is flagged as a regression

    def run_benchmark(self, benchmark_name: str, task_fn) -> Dict[str, Any]:
        """Measures the execution time of a task function and logs the benchmark output."""
        start_time = time.perf_counter()
        try:
            task_fn()
            success = True
            error = None
        except Exception as e:
            success = False
            error = str(e)
            
        elapsed = (time.perf_counter() - start_time) * 1000.0  # in ms
        
        result = {
            "name": benchmark_name,
            "latency_ms": elapsed,
            "success": success,
            "error": error,
            "timestamp": time.time()
        }
        
        # Save to performance memory
        self.memory.memorize("performance", f"bench_{benchmark_name}_{int(time.time())}", result)
        self.check_for_regression(benchmark_name, elapsed)
        
        return result

    def check_for_regression(self, name: str, current_ms: float) -> bool:
        """Compares current benchmark to historical average and alerts if speed degrades."""
        history = self.memory.recall_layer("performance", limit=20)
        relevant = [h["value"] for h in history if h["value"].get("name") == name]
        
        if len(relevant) < 3:
            return False  # Not enough data to assess baseline yet
            
        avg_ms = sum(r["latency_ms"] for r in relevant) / len(relevant)
        if current_ms > avg_ms * self.regression_threshold:
            logger.warning(
                "PERFORMANCE REGRESSION DETECTED on '%s': Current %.2f ms, Avg baseline: %.2f ms",
                name, current_ms, avg_ms
            )
            return True
            
        return False
