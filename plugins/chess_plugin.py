from typing import Any, Dict

import discord

from chess.service import get_chess_manager, process_dm_move
from helper import is_command_message
from plugin import BasePlugin


class ChessPlugin(BasePlugin):
    name = "chess"
    version = "1.0.0"
    enabled = True

    def on_unload(self) -> None:
        bot = getattr(self, "_bot", None)
        listener = getattr(self, "_listener", None)
        if bot is not None and listener is not None:
            bot.remove_listener(listener, "on_message")
            self._listener = None

    def run(self, context: Dict[str, Any]) -> Any:
        bot = context.get("bot")
        if bot is None:
            return {"status": "skipped"}

        old = getattr(bot, "_chess_listener_cb", None)
        if old is not None:
            bot.remove_listener(old, "on_message")

        async def on_dm_chess_message(message: discord.Message) -> None:
            if message.author.bot:
                return
            if not isinstance(message.channel, discord.DMChannel):
                return
            if is_command_message(message.content):
                return

            manager = get_chess_manager(bot)
            game = manager.get_game(message.author.id)
            if game is None or game.finished:
                return

            ok, err = await process_dm_move(bot, game, message.author.id, message.content)
            if not ok and err:
                await message.reply(err, mention_author=False)

        self._bot = bot
        self._listener = on_dm_chess_message
        bot._chess_listener_cb = on_dm_chess_message
        bot.add_listener(on_dm_chess_message, "on_message")
        return {"status": "attached"}
