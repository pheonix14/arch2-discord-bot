from typing import Any, Dict

import discord

from grabber.dropper import get_grabber_store
from plugin import BasePlugin
from pogo_link.watcher import get_pogo_store, process_pogo_message


class PogoPlugin(BasePlugin):
    name = "pogo_link"
    version = "1.0.0"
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
        announce = bool(self.config.get("pogo_announce", False))

        async def on_message(message: discord.Message) -> None:
            embed = await process_pogo_message(
                bot=bot,
                pogo_store=pogo_store,
                grabber_store=grabber_store,
                message=message,
                logger=self.logger,
                fallback_bot_id=fallback_bot_id,
            )
            if embed is None or not announce:
                return
            try:
                await message.channel.send(embed=embed)
            except discord.HTTPException as exc:
                self.logger.warning("Failed to send Pogo reward embed: %s", exc)

        bot.add_listener(on_message, "on_message")
        bot._pogo_listener_cb = on_message
        bot._pogo_listener_attached = True
        self._bot = bot
        self._listener = on_message
        self.logger.info("PogoPlugin message listener attached.")
        return {"status": "attached"}
