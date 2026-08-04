"""
Task Planner - decomposes goals into steps, manages dependencies, and sequences execution.
"""
import logging
import re

logger = logging.getLogger(__name__)


def _contains_phrase(text: str, phrase: str) -> bool:
    text = re.sub(r"\s+", " ", (text or "").lower()).strip()
    phrase = re.sub(r"\s+", " ", (phrase or "").lower()).strip()
    if not phrase:
        return False
    pattern = r"(?<!\w)" + re.escape(phrase).replace(r"\ ", r"\s+") + r"(?!\w)"
    return re.search(pattern, text) is not None


class TaskPlanner:
    def __init__(self, registry=None):
        self.registry = registry

    def plan(self, spoken_goal: str) -> list:
        """
        Decomposes a spoken goal into a sequential list of steps.
        Each step defines a capability name and parameter mapping.
        """
        goal_clean = spoken_goal.lower().strip()
        
        # Split compound goals using sequencing keywords
        # Order of keywords: split by more explicit sequencing first
        delimiters = [r"\band\s+then\b", r"\bthen\b", r"\bfollowed\s+by\b", r"\bafter\s+that\b"]
        
        # Construct a regex pattern matching any of the delimiters
        pattern = "|".join(delimiters)
        segments = re.split(pattern, goal_clean)
        
        steps = []
        for segment in segments:
            seg_clean = segment.strip()
            if seg_clean:
                steps.extend(self._resolve_step(seg_clean))
                
        logger.info(f"Generated execution plan with {len(steps)} steps for goal: '{spoken_goal}'")
        return steps

    def _resolve_step(self, command: str) -> list:
        """Helper to resolve a single action segment into a capability step."""
        # Simple rule-based capability mapping. If a registry exists, we try to match the registered capability name.
        if self.registry:
            # Check for matches against registered capabilities
            for cap_name in self.registry.list_capabilities():
                # If the capability name or its keywords are in the command segment
                if _contains_phrase(command, cap_name.replace("_", " ")) or _contains_phrase(command, cap_name):
                    # Extract parameters if we can, else pass the whole command segment
                    params = {"cmd": command}
                    return [{"capability": cap_name, "params": params}]

        # Default fallback is mapping directly to command routing
        return [{"capability": "legacy_routing", "params": {"cmd": command}}]
