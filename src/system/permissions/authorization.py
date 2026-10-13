"""
Authorization Manager - manages permission lifetimes, capability authorizations, and user consents.
"""
import os
import json
import logging
import datetime

logger = logging.getLogger(__name__)


class AuthorizationManager:
    def __init__(self):
        # Resolve path to consent_store.json
        from src.config.settings import PERSIST_DIR
        self.log_dir = os.path.join(PERSIST_DIR, "logs")
        self.store_path = os.path.join(self.log_dir, "consent_store.json")
        os.makedirs(self.log_dir, exist_ok=True)
        
        self.consents = {}
        self.trusted_apps = {"calc.exe", "notepad.exe", "cmd.exe", "explorer.exe", "spotify.exe", "chrome.exe"}

        self._load_consents()

    def _load_consents(self):
        """Loads persistent user consents from local JSON storage."""
        if os.path.exists(self.store_path):
            try:
                with open(self.store_path, "r", encoding="utf-8") as f:
                    self.consents = json.load(f)
                logger.info(f"Loaded {len(self.consents)} user consents from storage.")
            except Exception as e:
                logger.error(f"Failed to load consent store: {e}")
                self.consents = {}
        else:
            self.consents = {}

    def _save_consents(self):
        """Saves current user consents to local JSON storage."""
        try:
            with open(self.store_path, "w", encoding="utf-8") as f:
                json.dump(self.consents, f, indent=4)
            logger.info("Saved user consents to storage.")
        except Exception as e:
            logger.error(f"Failed to save consent store: {e}")

    def check_permission(self, capability_name: str, scope: str = "default") -> bool:
        """
        Validates if user consent exists and remains valid for a capability.
        Returns True if authorized, False otherwise.
        """
        consent_key = f"{capability_name}:{scope}"
        
        # Predefined/system capabilities are implicitly trusted for now
        implicit_capabilities = [
            "tell_time", "tell_date", "tell_day", "motivate", "joke", 
            "intro", "how_are_you", "thanks", "greet_time", "capabilities"
        ]
        if capability_name in implicit_capabilities:
            return True

        # Check if consent exists in local memory
        consent = self.consents.get(consent_key, False)
        if consent is True or (isinstance(consent, dict) and consent.get("granted") is True):
            logger.info(f"Authorization check passed for {consent_key}")
            return True
            
        logger.warning(f"Authorization check failed for {consent_key}")
        return False

    def is_app_trusted(self, app_name: str) -> bool:
        """Checks if a local desktop application is in the trust registry."""
        return app_name.lower() in self.trusted_apps

    def grant_consent(self, capability_name: str, scope: str = "default"):
        consent_key = f"{capability_name}:{scope}"
        self.consents[consent_key] = {
            "granted": True,
            "granted_at": datetime.datetime.now().isoformat(),
            "capability": capability_name,
            "scope": scope,
        }
        logger.info(f"Consent granted for {consent_key}")
        self._save_consents()

    def revoke_consent(self, capability_name: str, scope: str = "default"):
        consent_key = f"{capability_name}:{scope}"
        self.consents[consent_key] = {
            "granted": False,
            "revoked_at": datetime.datetime.now().isoformat(),
            "capability": capability_name,
            "scope": scope,
        }
        logger.info(f"Consent revoked for {consent_key}")
        self._save_consents()

    def list_consents(self) -> dict:
        """Return normalized consent records for diagnostics/settings UI."""
        normalized = {}
        for key, value in self.consents.items():
            if isinstance(value, dict):
                normalized[key] = dict(value)
            else:
                capability, _, scope = key.partition(":")
                normalized[key] = {
                    "granted": bool(value),
                    "capability": capability,
                    "scope": scope or "default",
                }
        return normalized

