import logging
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

import discord
from discord.ext import commands

from helper import (
    build_embed,
    deliver_embed,
    discover_python_files,
    get_preference_store,
    load_subclasses_from_file,
)


class BasePrefixCommand(ABC):
    """Base class for plug-and-play prefix commands."""

    name: str = ""
    description: str = "No description provided."
    usage: str = ""
    aliases: List[str] = []
    category: str = "General"
    enabled: bool = True
    hidden: bool = False
    admin_only: bool = False
    supports_mute: bool = True
    allow_dm: bool = False

    def __init__(self, bot: commands.Bot, logger: logging.Logger, config: Dict[str, Any]):
        self.bot = bot
        self.logger = logger
        self.config = config
        if not self.usage:
            self.usage = self.name

    @abstractmethod
    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        """Run the prefix command logic."""
        raise NotImplementedError

    async def reply_embed(self, ctx: commands.Context, embed: discord.Embed) -> None:
        """Deliver an embed via DM (if allow_dm and enabled) or in-channel."""
        await deliver_embed(self.bot, ctx, self.name, self.allow_dm, embed)

    async def _handle_preference_action(self, ctx: commands.Context, action: str) -> bool:
        """Handle '<command> mute|unmute|dm' preferences. Returns True if handled."""
        if ctx.guild is None:
            return False

        prefs = get_preference_store(self.bot)
        if action in ("mute", "unmute"):
            if not self.supports_mute or self.hidden:
                await ctx.reply(
                    embed=build_embed(
                        "Not Supported",
                        f"Notification muting is not available for `{self.name}`.",
                    ),
                    mention_author=False,
                )
                return True
            muted = action == "mute"
            prefs.set_muted(ctx.guild.id, ctx.author.id, self.name, muted)
            state_text = "muted" if muted else "unmuted"
            await ctx.reply(
                embed=build_embed(
                    "Notifications Updated",
                    f"Notifications and updates for `{self.name}` are now {state_text}.",
                ),
                mention_author=False,
            )
            return True

        if action == "dm":
            if not self.allow_dm or self.hidden:
                await ctx.reply(
                    embed=build_embed(
                        "DM Not Allowed",
                        f"`{self.name}` cannot be sent to DM.",
                    ),
                    mention_author=False,
                )
                return True
            dm_on = prefs.toggle_dm(ctx.guild.id, ctx.author.id, self.name)
            state_text = "enabled (responses will be sent to DM)" if dm_on else "disabled (responses will stay in channel)"
            await ctx.reply(
                embed=build_embed(
                    "DM Delivery Updated",
                    f"DM delivery for `{self.name}` is now {state_text}.",
                ),
                mention_author=False,
            )
            return True

        return False

    def to_discord_command(self) -> commands.Command:
        """Wrap execute into a discord.ext.commands.Command."""
        cmd_instance = self

        async def _callback(ctx: commands.Context, *, raw_args: str = "") -> None:
            parts = raw_args.split() if raw_args else []
            if len(parts) == 1 and parts[0].lower() in ("mute", "unmute", "dm"):
                handled = await cmd_instance._handle_preference_action(ctx, parts[0].lower())
                if handled:
                    return
            await cmd_instance.execute(ctx, *parts)

        return commands.Command(
            _callback,
            name=self.name,
            help=self.description,
            aliases=list(self.aliases),
        )


class CommandManager:
    """Discovers, loads, and registers prefix commands onto the bot."""

    def __init__(
        self,
        command_dir: str,
        bot: commands.Bot,
        logger: logging.Logger,
        config: Optional[Dict[str, Any]] = None,
    ):
        self.command_dir = command_dir
        self.bot = bot
        self.logger = logger
        self.config = config or {}
        self.commands: Dict[str, BasePrefixCommand] = {}

    def discover_and_load(self) -> None:
        """Scan command_dir recursively and register enabled prefix commands."""
        for module_key, file_path in discover_python_files(self.command_dir):
            classes = load_subclasses_from_file(
                file_path=file_path,
                module_prefix="commands",
                module_key=module_key,
                base_class=BasePrefixCommand,
                logger=self.logger,
            )
            for cls in classes:
                try:
                    instance = cls(bot=self.bot, logger=self.logger, config=self.config)
                    if not instance.enabled or not instance.name:
                        continue
                    discord_cmd = instance.to_discord_command()
                    if self.bot.get_command(instance.name):
                        self.bot.remove_command(instance.name)
                    self.bot.add_command(discord_cmd)
                    self.commands[instance.name] = instance
                    self.logger.debug("Loaded prefix command: %s", instance.name)
                except Exception as exc:
                    self.logger.error(
                        "Failed to load prefix command %s: %s", cls.__name__, exc
                    )
        self.logger.info("Loaded %d prefix command(s).", len(self.commands))

    def unload_all(self) -> None:
        """Unregister all loaded prefix commands from the bot."""
        for name in list(self.commands.keys()):
            self.bot.remove_command(name)
            self.logger.debug("Unloaded prefix command: %s", name)
        self.commands.clear()
