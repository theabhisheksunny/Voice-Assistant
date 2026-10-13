"""
Task Planner - decomposes a spoken goal into an ordered list of executable
steps.

Routing philosophy: the planner only decides *segmentation* (how many steps a
compound command contains) and leaves per-step intent resolution to the proven
``legacy_process`` router via the ``legacy_routing`` pseudo-capability. This
keeps the well-tested keyword routing authoritative while adding reliable
multi-step handling.

Splitting rules (ordered, conservative to avoid breaking single commands):
1. Explicit sequencing phrases always split: "then", "and then", "after that",
   "followed by", "next", "finally".
2. A bare "and" (or comma) splits ONLY when the following segment clearly
   begins with an action verb (open/play/search/...). This prevents breaking
   natural content such as "search for cats and dogs" while still handling
   "open notepad and play music".
"""
import logging
import re

logger = logging.getLogger(__name__)

# Verbs that mark the start of an independent action command. Used to decide
# whether a bare "and"/comma separates two commands or is part of one command's
# content.
ACTION_VERBS = {
    "open", "launch", "start", "run", "close", "quit", "exit",
    "play", "pause", "resume", "stop", "search", "google", "find",
    "look", "browse", "show", "go", "visit", "set", "turn", "mute",
    "unmute", "increase", "decrease", "take", "read", "clear", "tell",
    "what", "lock", "shutdown", "restart", "sleep", "hibernate",
    "minimize", "maximize", "snap", "switch", "type", "press", "copy",
    "paste", "translate", "calculate", "screenshot", "next", "previous",
}

# Explicit sequencing delimiters that always indicate separate steps.
_EXPLICIT_DELIMITERS = [
    r"\band\s+then\b",
    r"\bthen\b",
    r"\bfollowed\s+by\b",
    r"\bafter\s+that\b",
    r"\bafter\s+which\b",
    r"\bnext\s*,\b",
    r"\bfinally\b",
]


def _contains_phrase(text: str, phrase: str) -> bool:
    text = re.sub(r"\s+", " ", (text or "").lower()).strip()
    phrase = re.sub(r"\s+", " ", (phrase or "").lower()).strip()
    if not phrase:
        return False
    pattern = r"(?<!\w)" + re.escape(phrase).replace(r"\ ", r"\s+") + r"(?!\w)"
    return re.search(pattern, text) is not None


def _starts_with_action_verb(segment: str) -> bool:
    segment = (segment or "").strip().lower()
    if not segment:
        return False
    first = segment.split(maxsplit=1)[0]
    return first in ACTION_VERBS


class TaskPlanner:
    def __init__(self, registry=None):
        self.registry = registry

    def plan(self, spoken_goal: str) -> list:
        """Decompose a spoken goal into a sequential list of steps."""
        goal_clean = re.sub(r"\s+", " ", (spoken_goal or "").lower()).strip()
        if not goal_clean:
            return []

        segments = self._split_segments(goal_clean)

        steps = []
        for segment in segments:
            seg_clean = segment.strip(" ,.")
            if seg_clean:
                steps.extend(self._resolve_step(seg_clean))

        if not steps:
            steps = [{"capability": "legacy_routing", "params": {"cmd": goal_clean}}]

        logger.info("Generated execution plan with %d step(s) for goal: '%s'", len(steps), spoken_goal)
        return steps

    def _split_segments(self, goal_clean: str) -> list:
        """Split a goal into command segments using the ordered rules."""
        # 1. Explicit sequencing phrases.
        pattern = "|".join(_EXPLICIT_DELIMITERS)
        parts = re.split(pattern, goal_clean)
        parts = [p.strip(" ,.") for p in parts if p and p.strip(" ,.")]

        # 2. Conservative bare "and"/comma split: only when the right side starts
        #    with an action verb (so it is clearly a second command).
        refined = []
        for part in parts:
            refined.extend(self._split_on_bare_conjunction(part))
        return refined or [goal_clean]

    def _split_on_bare_conjunction(self, segment: str) -> list:
        """Split on ' and ' / ', ' only when the tail is a new action command."""
        tokens = re.split(r"\s+(?:and|,)\s+", segment)
        if len(tokens) <= 1:
            return [segment]

        result = []
        buffer = tokens[0]
        for tail in tokens[1:]:
            if _starts_with_action_verb(tail):
                if buffer.strip():
                    result.append(buffer.strip())
                buffer = tail
            else:
                # Keep as part of the current command's content.
                buffer = f"{buffer} and {tail}"
        if buffer.strip():
            result.append(buffer.strip())
        return result

    def _resolve_step(self, command: str) -> list:
        """Resolve a single action segment into a capability step.

        If a registered capability name clearly matches the segment, bind
        directly to it; otherwise defer to the proven keyword router via
        ``legacy_routing``.
        """
        if self.registry:
            for cap_name in self.registry.list_capabilities():
                if _contains_phrase(command, cap_name.replace("_", " ")) or _contains_phrase(command, cap_name):
                    return [{"capability": cap_name, "params": {"cmd": command}}]

        return [{"capability": "legacy_routing", "params": {"cmd": command}}]
