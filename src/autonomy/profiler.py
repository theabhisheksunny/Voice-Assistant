"""Profiler Engine - profiles CPU, memory, latencies, and active resource utilization."""
import os
import time
import psutil
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)


class ProfilerEngine:
    """Measures system resource parameters, active handle counts, and execution metrics."""
    def __init__(self):
        self.process = psutil.Process(os.getpid())
        self.startup_time = time.time()

    def get_system_metrics(self) -> Dict[str, Any]:
        """Reads process CPU, memory usage, open files, and active threads."""
        try:
            mem_info = self.process.memory_info()
            cpu_usage = self.process.cpu_percent(interval=0.1)
            num_threads = self.process.num_threads()
            open_files = len(self.process.open_files())
        except Exception:
            logger.exception("Failed to retrieve system profiling metrics.")
            mem_info = None
            cpu_usage = 0.0
            num_threads = 0
            open_files = 0

        return {
            "cpu_percent": cpu_usage,
            "memory_rss_mb": (mem_info.rss / (1024 * 1024)) if mem_info else 0.0,
            "memory_vms_mb": (mem_info.vms / (1024 * 1024)) if mem_info else 0.0,
            "thread_count": num_threads,
            "open_files_count": open_files,
            "uptime_seconds": time.time() - self.startup_time
        }
        
    def profile_execution(self, func_name: str, start_time: float) -> Dict[str, Any]:
        """Calculates process latency details for speech, synthesizers, and key interfaces."""
        latency = (time.time() - start_time) * 1000.0  # in ms
        logger.debug("Profiled execution of '%s': %.2f ms", func_name, latency)
        return {
            "function": func_name,
            "latency_ms": latency,
            "timestamp": time.time()
        }
