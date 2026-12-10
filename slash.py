import logging
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, Union

from discord import app_commands
from discord.ext import commands

from helper import discover_python_files, load_subclasses_from_file


class BaseSlashCommand(ABC):
    """Base class for plug-and-play application (slash) commands."""

    name: str = ""
    description: str = "No description provided."
    category: str = "General"
    enabled: bool = True
    hidden: bool = False
    admin_only: bool = False

    def __init__(self, bot: commands.Bot, logger: logging.Logger, config: Dict[str, Any]):
        self.bot = bot
        self.logger = logger
        self.config = config

    @abstractmethod
    def build_command(self) -> Union[app_commands.Command, app_commands.Group]:
        """Return an app_commands.Command or Group instance ready for bot.tree."""
        raise NotImplementedError


class SlashManager:
    """Discovers, loads, and registers slash commands onto bot.tree."""

    def __init__(
        self,
        slash_dir: str,
        bot: commands.Bot,
        logger: logging.Logger,
        config: Optional[Dict[str, Any]] = None,
    ):
        self.slash_dir = slash_dir
        self.bot = bot
        self.logger = logger
        self.config = config or {}
        self.commands: Dict[str, BaseSlashCommand] = {}

    def discover_and_load(self) -> None:
        """Scan slash_dir recursively and register enabled slash commands."""
        for module_key, file_path in discover_python_files(self.slash_dir):
            classes = load_subclasses_from_file(
                file_path=file_path,
                module_prefix="slash_commands",
                module_key=module_key,
                base_class=BaseSlashCommand,
                logger=self.logger,
            )
            for cls in classes:
                try:
                    instance = cls(bot=self.bot, logger=self.logger, config=self.config)
                    if not instance.enabled or not instance.name:
                        continue
                    app_cmd = instance.build_command()
                    self.bot.tree.remove_command(app_cmd.name)
                    self.bot.tree.add_command(app_cmd)
                    self.commands[instance.name] = instance
                    self.logger.debug("Loaded slash command: /%s", instance.name)
                except Exception as exc:
                    self.logger.error(
                        "Failed to load slash command %s: %s", cls.__name__, exc
                    )
        self.logger.info("Loaded %d slash command(s).", len(self.commands))

    async def sync(self) -> int:
        """Sync loaded application commands with Discord."""
        synced = await self.bot.tree.sync()
        self.logger.info("Synced %d slash command(s).", len(synced))
        return len(synced)

    def unload_all(self) -> None:
        """Remove all loaded slash commands from bot.tree."""
        for name in list(self.commands.keys()):
            self.bot.tree.remove_command(name)
            self.logger.debug("Unloaded slash command: /%s", name)
        self.commands.clear()
