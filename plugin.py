import logging
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from helper import discover_python_files, load_subclasses_from_file


class BasePlugin(ABC):
    """Base class that all plug-and-play modules must inherit from."""

    name: str = "unnamed_plugin"
    version: str = "1.0.0"
    enabled: bool = True

    def __init__(self, logger: logging.Logger, config: Optional[Dict[str, Any]] = None):
        self.logger = logger
        self.config = config or {}

    def on_load(self) -> None:
        """Called when the plugin is loaded by the manager."""
        pass

    def on_unload(self) -> None:
        """Called when the plugin is unloaded."""
        pass

    @abstractmethod
    def run(self, context: Dict[str, Any]) -> Any:
        """Main execution hook for the plugin."""
        raise NotImplementedError


class PluginManager:
    """Discovers, loads, and executes plugins from a target directory."""

    def __init__(
        self,
        plugin_dir: str,
        logger: logging.Logger,
        config: Optional[Dict[str, Any]] = None,
    ):
        self.plugin_dir = plugin_dir
        self.logger = logger
        self.config = config or {}
        self.plugins: Dict[str, BasePlugin] = {}

    def discover_and_load(self) -> None:
        """Scan plugin_dir recursively and load valid BasePlugin subclasses."""
        for module_key, file_path in discover_python_files(self.plugin_dir):
            classes = load_subclasses_from_file(
                file_path=file_path,
                module_prefix="plugins",
                module_key=module_key,
                base_class=BasePlugin,
                logger=self.logger,
            )
            for cls in classes:
                try:
                    instance = cls(logger=self.logger, config=self.config)
                    if not instance.enabled:
                        self.logger.info("Skipping disabled plugin: %s", instance.name)
                        continue
                    instance.on_load()
                    self.plugins[instance.name] = instance
                    self.logger.debug(
                        "Loaded plugin: %s (v%s)", instance.name, instance.version
                    )
                except Exception as exc:
                    self.logger.error(
                        "Failed to initialize plugin class %s: %s", cls.__name__, exc
                    )
        self.logger.info("Loaded %d plugin(s).", len(self.plugins))

    def run_all(self, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Execute all loaded plugins and return their results keyed by plugin name."""
        ctx = context or {}
        results: Dict[str, Any] = {}
        for name, plugin in self.plugins.items():
            try:
                results[name] = plugin.run(ctx)
            except Exception as exc:
                self.logger.error("Error running plugin %s: %s", name, exc)
        return results

    def unload_all(self) -> None:
        """Unload all active plugins cleanly."""
        for name, plugin in list(self.plugins.items()):
            try:
                plugin.on_unload()
                self.logger.debug("Unloaded plugin: %s", name)
            except Exception as exc:
                self.logger.error("Error unloading plugin %s: %s", name, exc)
        self.plugins.clear()

    def list_plugins(self) -> List[str]:
        """Return names of all currently loaded plugins."""
        return list(self.plugins.keys())
