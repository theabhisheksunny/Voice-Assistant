"""
Capability Registry - manages dynamic registration and execution of agent tools.
"""
import logging

logger = logging.getLogger(__name__)


class Capability:
    def __init__(self, name: str, handler, metadata: dict = None):
        self.name = name
        self.handler = handler
        # Metadata contains parameter schemas, risk levels, and permissions
        self.metadata = metadata or {
            "risk_tier": "Low",  # Low, Medium, High
            "required_scope": "default",
            "required_autonomy": "assisted",
            "allowed_sessions": ["personal", "professional"],
            "parameters": {}  # dict of param_name: type_description or json-schema dict
        }

    def validate_params(self, params: dict) -> bool:
        """Validates that parameters match defined schema keys."""
        schema = self.metadata.get("parameters", {})
        for key, value in schema.items():
            # If the schema value is a dict, it might describe if it's required
            required = True
            if isinstance(value, dict) and "required" in value:
                required = value.get("required", True)
            
            if required and key not in params:
                logger.warning(f"Validation Error: Missing required parameter '{key}' for capability '{self.name}'")
                return False
        return True


class CapabilityRegistry:
    def __init__(self):
        self._capabilities = {}

    def register(self, name: str, handler, metadata: dict = None):
        """Registers an action handler for a capability."""
        self._capabilities[name] = Capability(name, handler, metadata)
        logger.info(f"Registered capability: {name}")

    def get(self, name: str) -> Capability:
        """Retrieves a capability by name. Returns None if not found."""
        return self._capabilities.get(name)

    def execute(self, name: str, params: dict, speech_engine=None):
        """Executes the handler of a capability with provided params."""
        cap = self.get(name)
        if not cap:
            raise ValueError(f"Capability '{name}' is not registered.")
            
        if not cap.validate_params(params):
            raise ValueError(f"Invalid parameters for capability '{name}'.")
            
        logger.info(f"Executing capability: {name} with params: {params}")
        import inspect
        try:
            sig = inspect.signature(cap.handler)
            params_list = list(sig.parameters.values())
        except Exception:
            params_list = []
            
        has_speech = False
        if params_list:
            first_param = params_list[0]
            if first_param.name in ['speech', 'speech_engine', 's']:
                has_speech = True
            elif first_param.kind == inspect.Parameter.VAR_POSITIONAL:
                has_speech = True
        
        if has_speech:
            return cap.handler(speech_engine, **params)
        else:
            return cap.handler(**params)

    def list_capabilities(self) -> list:
        return list(self._capabilities.keys())
