from typing import Any, Dict

import discord

from eco.service import get_eco_ledger
from helper import is_command_message
from plugin import BasePlugin
from quiz.service import get_quiz_store, handle_quiz_guess


class QuizPlugin(BasePlugin):
    name = "quiz"
    version = "1.0.0"
    enabled = True

    def on_unload(self) -> None:
        bot = getattr(self, "_bot", None)
        listener = getattr(self, "_listener", None)
        if bot is not None and listener is not None:
            bot.remove_listener(listener, "on_message")
            bot._quiz_listener_attached = False
            self._listener = None

    def run(self, context: Dict[str, Any]) -> Any:
        bot = context.get("bot")
        if bot is None:
            return {"status": "skipped"}

        old = getattr(bot, "_quiz_listener_cb", None)
        if old is not None:
            bot.remove_listener(old, "on_message")

        quiz_store = get_quiz_store(bot)
        eco_ledger = get_eco_ledger(bot)

        async def on_message(message: discord.Message) -> None:
            if message.author.bot or message.guild is None:
                return
            if is_command_message(bot, message):
                return
            if quiz_store.get_active_quiz(message.channel.id) is None:
                return

            embed = handle_quiz_guess(
                quiz_store=quiz_store,
                eco_ledger=eco_ledger,
                guild_id=message.guild.id,
                channel_id=message.channel.id,
                user=message.author,
                guess=message.content,
                via_message=True,
            )
            if embed is None:
                return
            try:
                await message.channel.send(embed=embed)
            except discord.HTTPException as exc:
                self.logger.warning("Failed to send quiz winner embed: %s", exc)

        bot.add_listener(on_message, "on_message")
        bot._quiz_listener_cb = on_message
        bot._quiz_listener_attached = True
        self._bot = bot
        self._listener = on_message
        self.logger.info("QuizPlugin message listener attached.")
        return {"status": "attached"}
