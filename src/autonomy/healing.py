"""Self-Healing Engine - manages code snapshots, candidate fixes, verification, and rollbacks."""
import os
import shutil
import logging
import time
from typing import Dict, Any, List, Optional
from src.autonomy.memory import CognitiveMemory
from src.autonomy.testing import AutonomyVerifier

logger = logging.getLogger(__name__)


class SelfHealingEngine:
    """Manages the autonomous self-healing execution loop, backups, and verification gates."""
    def __init__(self, memory: CognitiveMemory):
        self.memory = memory
        self.verifier = AutonomyVerifier()
        self.backup_suffix = ".autobak"

    def create_snapshot(self, file_path: str) -> bool:
        """Creates a recovery snapshot of a source file before modifications are applied."""
        if not os.path.exists(file_path):
            logger.warning("Cannot snapshot non-existent file: %s", file_path)
            return False
        try:
            backup_path = file_path + self.backup_suffix
            shutil.copy2(file_path, backup_path)
            logger.info("Successfully created code snapshot for: %s", file_path)
            return True
        except Exception:
            logger.exception("Failed to create snapshot for file: %s", file_path)
            return False

    def rollback_snapshot(self, file_path: str) -> bool:
        """Restores a source file to its backup snapshot state, removing the backup afterwards."""
        backup_path = file_path + self.backup_suffix
        if not os.path.exists(backup_path):
            logger.error("Snapshot backup not found for rollback: %s", backup_path)
            return False
        try:
            shutil.copy2(backup_path, file_path)
            os.remove(backup_path)
            logger.info("Successfully rolled back file to snapshot: %s", file_path)
            return True
        except Exception:
            logger.exception("Failed to rollback snapshot for file: %s", file_path)
            return False

    def discard_snapshot(self, file_path: str) -> bool:
        """Deletes the backup snapshot after successful validation."""
        backup_path = file_path + self.backup_suffix
        if os.path.exists(backup_path):
            try:
                os.remove(backup_path)
                logger.info("Discarded code backup snapshot for: %s", file_path)
                return True
            except Exception:
                logger.exception("Failed to delete backup file: %s", backup_path)
        return False

    def attempt_auto_repair(self, file_path: str, proposed_code: str, problem_desc: str, root_cause: str) -> bool:
        """Attempts to apply a proposed patch, validating syntax and test suites, rolling back on failure."""
        logger.info("Initiating autonomous self-healing attempt on file: %s", file_path)
        
        # 1. Create backup snapshot
        if not self.create_snapshot(file_path):
            logger.error("Aborting repair attempt: failed to secure file snapshot.")
            return False
            
        # 2. Write proposed code
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(proposed_code)
        except Exception as e:
            logger.error("Failed to write proposed patch to file: %s", e)
            self.rollback_snapshot(file_path)
            return False
            
        # 3. Verify correctness using validation cascade
        verification = self.verifier.verify_change(file_path)
        
        if verification["success"]:
            # Discard backup and commit fix to memory
            self.discard_snapshot(file_path)
            self.memory.record_fix(
                problem=problem_desc,
                root_cause=root_cause,
                solution="Applied proposed patch replacement successfully.",
                perf_diff="N/A",
                confidence=0.95,
                recommendations="Verify code runtime execution."
            )
            logger.info("Self-healing repair succeeded on: %s", file_path)
            return True
        else:
            # Rollback to prevent leaving code in broken state
            logger.warning("Verification failed: %s. Rolling back patch immediately.", verification["message"])
            self.rollback_snapshot(file_path)
            
            # Record failed attempt details in Memory for learning
            self.memory.memorize(
                layer="development",
                key=f"failed_fix_{int(time.time())}",
                value={
                    "file_path": file_path,
                    "problem": problem_desc,
                    "error": verification["message"],
                    "timestamp": time.time()
                }
            )
            return False
