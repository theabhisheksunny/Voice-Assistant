"""
Risk Gatekeeper - intercepts execution requests and performs risk assessment & human-in-the-loop (HITL) checks.
"""
import logging
import re

logger = logging.getLogger(__name__)

RISK_ORDER = {"Low": 1, "Medium": 2, "High": 3}


class RiskGatekeeper:
    def __init__(self, speech=None):
        self.speech = speech
        from src.config.settings import HITL_THRESHOLD
        self.hitl_threshold = HITL_THRESHOLD if HITL_THRESHOLD in RISK_ORDER else "Medium"

    def evaluate_and_prompt(self, capability_name: str, params: dict, metadata: dict) -> bool:
        """
        Evaluates the risk of a capability call and prompts the user if it meets the HITL threshold.
        Returns True if execution can proceed, False if blocked or rejected by the user.
        """
        metadata = metadata or {}
        risk_tier = metadata.get("risk_tier", "Low")
        
        # Actions below the configured threshold proceed automatically.
        if RISK_ORDER.get(risk_tier, 1) < RISK_ORDER.get(self.hitl_threshold, 2):
            logger.info(f"Gatekeeper: Low risk capability '{capability_name}' approved automatically.")
            return True

        logger.info(f"Gatekeeper: Intercepted capability '{capability_name}' with risk tier '{risk_tier}'")

        # High/Medium risk requires validation
        if self.speech:
            prompt_msg = f"I need your approval to execute {capability_name.replace('_', ' ')}. Should I proceed?"
            self.speech.speak(prompt_msg)
            
            # Start listening for confirmation
            response = self.speech.listen_active()
            if not response:
                self.speech.speak("No response received. Cancelling action.")
                logger.warning(f"Gatekeeper: Action '{capability_name}' blocked due to timeout/no response.")
                return False
                
            if self._is_affirmative(response):
                self.speech.speak("Proceeding.")
                logger.info(f"Gatekeeper: User approved execution of '{capability_name}'")
                return True
            else:
                self.speech.speak("Action cancelled.")
                logger.warning(f"Gatekeeper: User rejected execution of '{capability_name}' (response: '{response}')")
                return False
        else:
            # If no speech engine is bound, default to unsafe block for High/Medium risk
            logger.warning(f"Gatekeeper: Blocked '{capability_name}' because speech engine is not present for confirmation.")
            return False

    def _is_affirmative(self, response: str) -> bool:
        """Return True only for clear approvals, with negative phrases taking precedence."""
        normalized = response.lower().strip()
        negative_pattern = r"\b(no|nope|nah|cancel|stop|don't|do not|not|never|deny|reject)\b"
        if re.search(negative_pattern, normalized):
            return False

        positive_pattern = r"\b(yes|yeah|yep|yup|sure|ok|okay|confirm|go ahead|do it|haan|allow|proceed)\b"
        return re.search(positive_pattern, normalized) is not None
