from typing import Any, Dict

import discord

from grabber.dropper import (
    build_drop_embed,
    get_grabber_store,
    should_spawn_drop,
    spawn_drop,
)
from helper import get_active_prefix, is_command_message
from plugin import BasePlugin


class GrabberPlugin(BasePlugin):
    name = "grabber"
    version = "1.0.0"
    enabled = True

    def on_unload(self) -> None:
        bot = getattr(self, "_bot", None)
        listener = getattr(self, "_listener", None)
        if bot is not None and listener is not None:
            bot.remove_listener(listener, "on_message")
            bot._grabber_listener_attached = False
            self._listener = None

    def run(self, context: Dict[str, Any]) -> Any:
        bot = context.get("bot")
        if bot is None:
            return {"status": "skipped"}

        old = getattr(bot, "_grabber_listener_cb", None)
        if old is not None:
            bot.remove_listener(old, "on_message")

        store = get_grabber_store(bot)
        amount_min = int(self.config.get("grabber_amount_min", 100))
        amount_max = int(self.config.get("grabber_amount_max", 500))
        drop_chance = float(self.config.get("grabber_drop_chance", 0.12))
        min_messages = int(self.config.get("grabber_min_messages", 5))
        cooldown = int(self.config.get("grabber_cooldown_seconds", 120))

        async def on_message(message: discord.Message) -> None:
            if message.author.bot or message.guild is None:
                return
            if is_command_message(bot, message):
                return

            guild_id = message.guild.id
            channel_id = message.channel.id
            prefix = get_active_prefix(bot, guild_id)

            if not should_spawn_drop(
                store=store,
                guild_id=guild_id,
                channel_id=channel_id,
                min_messages=min_messages,
                cooldown_seconds=cooldown,
                drop_chance=drop_chance,
            ):
                return

            drop = spawn_drop(
                store=store,
                guild_id=guild_id,
                channel_id=channel_id,
                amount_min=amount_min,
                amount_max=amount_max,
            )
            embed = build_drop_embed(drop["amount"], drop["code"], prefix)
            try:
                await message.channel.send(embed=embed)
            except discord.HTTPException as exc:
                store.pop_active_drop(channel_id)
                self.logger.warning("Failed to send money drop in %s: %s", channel_id, exc)

        bot.add_listener(on_message, "on_message")
        bot._grabber_listener_cb = on_message
        bot._grabber_listener_attached = True
        self._bot = bot
        self._listener = on_message
        self.logger.info("GrabberPlugin message listener attached.")
        return {"status": "attached"}
