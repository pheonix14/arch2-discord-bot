from typing import Any, Dict

import discord

from grabber.dropper import get_grabber_store
from plugin import BasePlugin
from pogo_link.watcher import get_pogo_store, process_pogo_message


async def _resolve_announce_channel(bot: Any, message: discord.Message, channel_id: Any):
    if not channel_id:
        return message.channel
    guild = getattr(message, "guild", None)
    target = guild.get_channel(channel_id) if guild and hasattr(guild, "get_channel") else None
    if target is None and hasattr(bot, "get_channel"):
        target = bot.get_channel(channel_id)
    if target is None and hasattr(bot, "fetch_channel"):
        try:
            target = await bot.fetch_channel(channel_id)
        except Exception:
            target = None
    return target if target is not None else message.channel


class PogoPlugin(BasePlugin):
    name = "pogo_link"
    version = "1.1.0"
    enabled = True

    def on_unload(self) -> None:
        bot = getattr(self, "_bot", None)
        listener = getattr(self, "_listener", None)
        if bot is not None and listener is not None:
            bot.remove_listener(listener, "on_message")
            bot._pogo_listener_attached = False
            self._listener = None

    def run(self, context: Dict[str, Any]) -> Any:
        bot = context.get("bot")
        if bot is None:
            return {"status": "skipped"}

        old = getattr(bot, "_pogo_listener_cb", None)
        if old is not None:
            bot.remove_listener(old, "on_message")

        pogo_store = get_pogo_store(bot)
        grabber_store = get_grabber_store(bot)
        fallback_bot_id = self.config.get("pogo_bot_id")

        async def on_message(message: discord.Message) -> None:
            embed = await process_pogo_message(
                bot=bot,
                pogo_store=pogo_store,
                grabber_store=grabber_store,
                message=message,
                logger=self.logger,
                fallback_bot_id=fallback_bot_id,
            )
            if embed is None or message.guild is None:
                return
            settings = pogo_store.get_settings(message.guild.id)
            if not settings.get("announce", True):
                return

            target_channel = await _resolve_announce_channel(
                bot,
                message,
                settings.get("announce_channel_id"),
            )
            try:
                await target_channel.send(embed=embed)
            except discord.HTTPException as exc:
                if target_channel is not message.channel:
                    try:
                        await message.channel.send(embed=embed)
                        return
                    except discord.HTTPException:
                        pass
                self.logger.warning("Failed to send Pogo reward embed: %s", exc)

        bot.add_listener(on_message, "on_message")
        bot._pogo_listener_cb = on_message
        bot._pogo_listener_attached = True
        self._bot = bot
        self._listener = on_message
        self.logger.info("PogoPlugin message listener attached.")
        return {"status": "attached"}
