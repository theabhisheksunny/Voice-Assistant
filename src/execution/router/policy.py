import os
import json
import logging
import datetime

logger = logging.getLogger(__name__)


class PolicyEngine:
    def __init__(self):
        from src.config.settings import PERSIST_DIR
        self.config_dir = os.path.join(PERSIST_DIR, "logs")
        self.config_path = os.path.join(self.config_dir, "policy_config.json")
        os.makedirs(self.config_dir, exist_ok=True)

        # Default policy configuration
        self.autonomy_level = "assisted"  # passive, assisted, autonomous
        self.restricted_hours = []  # e.g. [23, 0, 1, 2, 3, 4] for quiet hours
        self.restricted_commands = [
            "format", "del /f", "rmdir /s", "taskkill /f /im explorer.exe",
            "reg delete", "drop database", "rm -rf"
        ]
        self._load_config()

    def _load_config(self):
        """Loads policy settings from local storage if available."""
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    config = json.load(f)
                    self.autonomy_level = config.get("autonomy_level", self.autonomy_level)
                    self.restricted_hours = config.get("restricted_hours", self.restricted_hours)
                    self.restricted_commands = config.get("restricted_commands", self.restricted_commands)
                logger.info("Loaded policy configuration from storage.")
            except Exception as e:
                logger.error(f"Failed to load policy configuration: {e}")

    def save_config(self):
        """Persists policy settings to local storage."""
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump({
                    "autonomy_level": self.autonomy_level,
                    "restricted_hours": self.restricted_hours,
                    "restricted_commands": self.restricted_commands
                }, f, indent=4)
            logger.info("Saved policy configuration to storage.")
        except Exception as e:
            logger.error(f"Failed to save policy configuration: {e}")

    def evaluate(self, command: str, capability_metadata: dict) -> bool:
        """
        Evaluates whether an action is allowed to proceed under safety policy.
        Returns True if allowed, False if blocked by policy constraints.
        """
        cmd_lower = command.lower().strip()
        
        # 1. Check for restricted hours
        current_hour = datetime.datetime.now().hour
        if current_hour in self.restricted_hours:
            logger.warning(f"Policy Block: Action attempted during restricted hour {current_hour}:00")
            return False

        # 2. Check for blocked command strings
        for blocked in self.restricted_commands:
            if blocked in cmd_lower:
                logger.warning(f"Policy Block: Command contains restricted pattern '{blocked}'")
                return False

        # 3. Check metadata restrictions if present
        if capability_metadata:
            required_autonomy = capability_metadata.get("required_autonomy", "assisted")
            # If system requires autonomous but we are passive/assisted, evaluate
            if required_autonomy == "autonomous" and self.autonomy_level in ["passive", "assisted"]:
                logger.warning(f"Policy Block: Capability requires '{required_autonomy}' level, but current level is '{self.autonomy_level}'")
                return False
            if required_autonomy == "assisted" and self.autonomy_level == "passive":
                logger.warning(f"Policy Block: Capability requires '{required_autonomy}' level, but current level is '{self.autonomy_level}'")
                return False

        logger.info("Policy check passed successfully.")
        return True
