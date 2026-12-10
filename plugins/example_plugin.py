from typing import Any, Dict

from plugin import BasePlugin


class ExamplePlugin(BasePlugin):
    name = "example"
    version = "1.0.0"
    enabled = True

    def on_load(self) -> None:
        self.logger.info("ExamplePlugin initialized.")

    def run(self, context: Dict[str, Any]) -> Any:
        self.logger.info("ExamplePlugin executed with base_dir=%s", context.get("base_dir"))
        return {"status": "ok"}
