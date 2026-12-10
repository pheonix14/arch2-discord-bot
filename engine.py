import json
import os
import sys
import time
from typing import Any, Dict, Set

import discord
from discord.ext import commands

from command import CommandManager
from helper import (
    get_active_prefix,
    is_guild_admin,
    resolve_message_prefixes,
    suggest_command,
)
from logger import setup_logger
from plugin import PluginManager
from reloader import WatchdogReloader, purge_feature_modules
from slash import SlashManager


class Engine:
    """Core runtime engine that wires config, logging, plugins, commands, and bot."""

    def __init__(self, config_path: str = "config/settings.json"):
        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        self._load_env()
        self.config_path = os.path.join(self.base_dir, config_path)
        self.config = self._load_config()

        log_dir = os.path.join(self.base_dir, self.config.get("log_dir", "logs"))
        self.logger = setup_logger(
            name=self.config.get("app_name", "archy"),
            log_dir=log_dir,
            log_file=self.config.get("log_file", "archy.log"),
            level=self.config.get("log_level", "INFO"),
        )

        intents = discord.Intents.default()
        intents.message_content = True

        self.bot = commands.Bot(
            command_prefix=resolve_message_prefixes,
            intents=intents,
            help_command=None,
            case_insensitive=True,
        )
        self.bot.start_time = time.time()

        plugin_dir = os.path.join(self.base_dir, self.config.get("plugin_dir", "plugins"))
        command_dir = os.path.join(self.base_dir, self.config.get("command_dir", "commands"))
        slash_dir = os.path.join(self.base_dir, self.config.get("slash_dir", "slash_commands"))

        self.plugin_manager = PluginManager(
            plugin_dir=plugin_dir,
            logger=self.logger,
            config=self.config,
        )
        self.command_manager = CommandManager(
            command_dir=command_dir,
            bot=self.bot,
            logger=self.logger,
            config=self.config,
        )
        self.slash_manager = SlashManager(
            slash_dir=slash_dir,
            bot=self.bot,
            logger=self.logger,
            config=self.config,
        )

        self.bot.engine = self
        self.bot.plugin_manager = self.plugin_manager
        self.bot.command_manager = self.command_manager
        self.bot.slash_manager = self.slash_manager

        self._synced = False
        self.reloader = WatchdogReloader(self)
        self._register_events()

    def _load_env(self) -> None:
        env_path = os.path.join(self.base_dir, ".env")
        if not os.path.exists(env_path):
            return
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())

    def _load_config(self) -> Dict[str, Any]:
        if not os.path.exists(self.config_path):
            return {}
        with open(self.config_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _register_events(self) -> None:
        @self.bot.event
        async def on_ready() -> None:
            if not self._synced:
                await self.slash_manager.sync()
                self._synced = True
                self.reloader.start()

            user_label = str(self.bot.user) if self.bot.user else "Unknown"
            self.logger.info("Connected to Discord as %s", user_label)
            if not getattr(self, "_presence_task_started", False):
                self._presence_task_started = True
                import asyncio
                import time

                start_ts = time.time()

                async def _presence_loop() -> None:
                    while not self.bot.is_closed():
                        elapsed = int(time.time() - start_ts)
                        hours, rem = divmod(elapsed, 3600)
                        mins, _ = divmod(rem, 60)
                        server_count = len(self.bot.guilds)
                        await self.bot.change_presence(
                            status=discord.Status.online,
                            activity=discord.Game(name=f"on {server_count} servers | Up {hours}h {mins}m"),
                        )
                        await asyncio.sleep(60)

                asyncio.create_task(_presence_loop())
            self.plugin_manager.run_all(
                {
                    "bot": self.bot,
                    "config": self.config,
                    "base_dir": self.base_dir,
                }
            )

        @self.bot.event
        async def on_command_error(ctx: commands.Context, error: commands.CommandError) -> None:
            if isinstance(error, commands.CommandNotFound):
                attempted = (ctx.invoked_with or "").strip()
                if not attempted or not any(ch.isalnum() for ch in attempted):
                    return
                guild_id = ctx.guild.id if ctx.guild else None
                display_prefix = ctx.prefix or get_active_prefix(self.bot, guild_id)
                if display_prefix.startswith("<@"):
                    display_prefix = get_active_prefix(self.bot, guild_id)
                suggestion = suggest_command(
                    self.command_manager,
                    attempted,
                    is_admin=is_guild_admin(ctx.author),
                )
                if suggestion:
                    text = f"Did you mean `{display_prefix}{suggestion}`?"
                else:
                    text = f"Command `{attempted}` not found. Use `{display_prefix}help`."
                try:
                    await ctx.reply(text, delete_after=10.0, mention_author=False)
                except discord.HTTPException:
                    pass
                return
            self.logger.error(
                "Command error in '%s': %s",
                ctx.command.name if ctx.command else "unknown",
                error,
            )

    def load_all(self) -> None:
        """Discover and load plugins, prefix commands, and slash commands."""
        self.logger.info("Discovering and loading modules...")
        self.plugin_manager.discover_and_load()
        self.command_manager.discover_and_load()
        self.slash_manager.discover_and_load()
        self.logger.info("Module loading completed.")

    async def apply_hot_reload(self, areas: Set[str]) -> None:
        """Hot-reload changed plugins, commands, slash commands, or restart on core edits."""
        self.logger.info("Processing update for: %s", ", ".join(sorted(areas)))
        try:
            if "core" in areas:
                self.logger.info("Core module updated; restarting process cleanly...")
                self.reloader.stop()
                self.plugin_manager.unload_all()
                await self.bot.close()
                os.execv(sys.executable, [sys.executable, *sys.argv])
                return

            if "config" in areas:
                self.config = self._load_config()
                self.plugin_manager.config = self.config
                self.command_manager.config = self.config
                self.slash_manager.config = self.config

            if "modules" in areas:
                purge_feature_modules()
                areas = areas | {"plugins", "commands", "slash_commands"}

            if "plugins" in areas or "config" in areas:
                self.plugin_manager.unload_all()
                self.plugin_manager.discover_and_load()
                self.plugin_manager.run_all(
                    {
                        "bot": self.bot,
                        "config": self.config,
                        "base_dir": self.base_dir,
                    }
                )

            if "commands" in areas or "config" in areas:
                self.command_manager.unload_all()
                self.command_manager.discover_and_load()

            if "slash_commands" in areas or "config" in areas:
                self.slash_manager.unload_all()
                self.slash_manager.discover_and_load()
                if "slash_commands" in areas:
                    await self.slash_manager.sync()

            self.logger.info("Hot-reload completed without interruption.")
        except Exception as exc:
            self.logger.error("Hot-reload failed: %s", exc)

    def start(self) -> None:
        """Load modules and start the Discord bot."""
        token = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
        if not token:
            self.logger.error("DISCORD_BOT_TOKEN not found. Set it in .env or environment.")
            raise SystemExit(1)

        self.logger.info("Starting engine...")
        self.load_all()
        self.logger.info("Connecting to Discord...")
        try:
            self.bot.run(token, log_handler=None)
        finally:
            self.stop()

    def stop(self) -> None:
        """Cleanly unload all modules and stop watchdog."""
        self.reloader.stop()
        self.slash_manager.unload_all()
        self.command_manager.unload_all()
        self.plugin_manager.unload_all()
        self.logger.info("Engine stopped.")
