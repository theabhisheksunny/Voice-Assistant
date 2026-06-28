"""Documentation Engine - maintains change logs and updates architecture docs."""
import os
import time
import logging

logger = logging.getLogger(__name__)


class DocumentationEngine:
    """Updates architecture and changelogs automatically during self-healing patches."""
    def __init__(self, doc_dir: str):
        self.doc_dir = doc_dir
        os.makedirs(self.doc_dir, exist_ok=True)
        self.changelog_path = os.path.join(self.doc_dir, "CHANGELOG.md")

    def record_changelog(self, change_desc: str):
        """Appends a new line entry to the active markdown changelog file."""
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        entry = f"- **{now_str}**: {change_desc}\n"
        try:
            with open(self.changelog_path, "a", encoding="utf-8") as f:
                f.write(entry)
            logger.info("Changelog recorded successfully: %s", change_desc)
        except Exception:
            logger.exception("Failed to write to CHANGELOG.md file.")
            
    def update_architecture_docs(self, summary_text: str):
        """Updates architecture outline documents."""
        arch_path = os.path.join(self.doc_dir, "ARCHITECTURE.md")
        try:
            with open(arch_path, "w", encoding="utf-8") as f:
                f.write(f"# System Architecture\n\nUpdated: {time.time()}\n\n{summary_text}\n")
            logger.info("Architecture documents updated.")
        except Exception:
            logger.exception("Failed to write ARCHITECTURE.md file.")
