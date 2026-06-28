"""Plugin Ecosystem - manages dynamic, hot-reloadable, sandboxed plugins."""
import os
import sys
import importlib.util
import logging
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)


class PluginBase:
    """Base class for all Baby Voice Assistant plugins. Must be subclassed by individual plugins."""
    name = "BasePlugin"
    version = "1.0.0"
    description = "Base plugin template."
    
    def initialize(self, registry_ref: Any) -> bool:
        """Initializes the plugin and registers its custom capabilities into the router registry."""
        raise NotImplementedError("Plugins must override the initialize method.")
        
    def shutdown(self) -> bool:
        """Cleans up resources when the plugin is unloaded."""
        return True


class PluginManager:
    """Scans, registers, and unloads modular, hot-reloadable voice assistant plugins."""
    def __init__(self, registry_ref: Any):
        self.registry = registry_ref
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.plugins_dir = os.path.join(project_root, "plugins")
        os.makedirs(self.plugins_dir, exist_ok=True)
        self.active_plugins: Dict[str, PluginBase] = {}

    def load_plugin(self, folder_name: str) -> bool:
        """Loads and initializes a plugin dynamically from the plugins folder."""
        plugin_path = os.path.join(self.plugins_dir, folder_name, "plugin.py")
        if not os.path.exists(plugin_path):
            logger.warning("Plugin file not found at: %s", plugin_path)
            return False
            
        try:
            module_name = f"plugins.{folder_name}.plugin"
            spec = importlib.util.spec_from_file_location(module_name, plugin_path)
            if spec is None or spec.loader is None:
                return False
                
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)
            
            # Find subclass of PluginBase
            plugin_class = None
            for attr_name in dir(module):
                attr = getattr(module, attr_name)
                if isinstance(attr, type) and issubclass(attr, PluginBase) and attr is not PluginBase:
                    plugin_class = attr
                    break
                    
            if plugin_class is None:
                logger.error("No valid subclass of PluginBase found in plugin: %s", folder_name)
                return False
                
            instance = plugin_class()
            logger.info("Loading plugin: %s v%s", instance.name, instance.version)
            
            # Initialize plugin inside a sandbox reference
            initialized = instance.initialize(self.registry)
            if initialized:
                self.active_plugins[folder_name] = instance
                return True
            else:
                logger.error("Failed to initialize plugin: %s", instance.name)
                return False
        except Exception:
            logger.exception("Failed to dynamically load plugin folder: %s", folder_name)
            return False

    def unload_plugin(self, folder_name: str) -> bool:
        """Safely shuts down and unloads a plugin."""
        if folder_name not in self.active_plugins:
            return False
        try:
            plugin = self.active_plugins[folder_name]
            logger.info("Unloading plugin: %s", plugin.name)
            plugin.shutdown()
            
            # Remove from active references
            del self.active_plugins[folder_name]
            
            # Remove module from sys.modules
            module_name = f"plugins.{folder_name}.plugin"
            if module_name in sys.modules:
                del sys.modules[module_name]
                
            return True
        except Exception:
            logger.exception("Failed to unload plugin: %s", folder_name)
            return False

    def reload_plugin(self, folder_name: str) -> bool:
        """Hot-reloads an active plugin."""
        self.unload_plugin(folder_name)
        return self.load_plugin(folder_name)

    def scan_and_load_all(self):
        """Scans the plugins/ directory and loads all valid subfolders."""
        if not os.path.exists(self.plugins_dir):
            return
        for item in os.listdir(self.plugins_dir):
            item_path = os.path.join(self.plugins_dir, item)
            if os.path.isdir(item_path):
                self.load_plugin(item)
