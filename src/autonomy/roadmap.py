"""Roadmap Manager - tracks developmental goals, milestones, and task completion states."""
import logging
from typing import Dict, List, Any

logger = logging.getLogger(__name__)


class RoadmapManager:
    """Saves planned, completed, and current developmental milestone states."""
    def __init__(self):
        self.milestones = [
            {"id": "v2_core", "title": "Cognitive Autonomy Core Integration", "completed": True},
            {"id": "v2_dashboard", "title": "Cognitive Dashboard Visualizer", "completed": False},
            {"id": "v2_plugins", "title": "Modular Sandboxing Plugin Platform", "completed": False}
        ]

    def get_milestones(self) -> List[Dict[str, Any]]:
        """Retrieves active developmental milestones."""
        return self.milestones

    def complete_milestone(self, milestone_id: str):
        """Flags a milestone as successfully completed."""
        for m in self.milestones:
            if m["id"] == milestone_id:
                m["completed"] = True
                logger.info("Milestone '%s' marked completed on developmental roadmap.", milestone_id)
                break
