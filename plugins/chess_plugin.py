import asyncio
from typing import Any, Dict

import discord

from chess.service import (
    CHESS_DYNAMIC_ITEMS,
    claim_draw_game,
    get_chess_manager,
    process_dm_move,
    resign_game,
    restore_active_games,
    send_board_to_player,
)
from helper import is_command_message
from plugin import BasePlugin


class ChessPlugin(BasePlugin):
    name = "chess"
    version = "1.1.0"
    enabled = True

    def on_unload(self) -> None:
        bot = getattr(self, "_bot", None)
        listener = getattr(self, "_listener", None)
        if bot is not None and listener is not None:
            bot.remove_listener(listener, "on_message")
            self._listener = None
        if bot is not None and hasattr(bot, "remove_dynamic_items"):
            bot.remove_dynamic_items(*CHESS_DYNAMIC_ITEMS)

    def run(self, context: Dict[str, Any]) -> Any:
        bot = context.get("bot")
        if bot is None:
            return {"status": "skipped"}

        old = getattr(bot, "_chess_listener_cb", None)
        if old is not None:
            bot.remove_listener(old, "on_message")

        if hasattr(bot, "add_dynamic_items"):
            bot.add_dynamic_items(*CHESS_DYNAMIC_ITEMS)

        try:
            loop = asyncio.get_running_loop()
            loop.create_task(restore_active_games(bot))
        except RuntimeError:
            pass

        async def on_dm_chess_message(message: discord.Message) -> None:
            if message.author.bot:
                return
            if not isinstance(message.channel, discord.DMChannel):
                return
            if is_command_message(bot, message):
                return

            manager = get_chess_manager(bot)
            game = manager.get_game(message.author.id)
            if game is None or game.finished:
                return

            lowered = message.content.strip().lower()
            if lowered in ("resign", "chess resign"):
                ok = await resign_game(bot, game, message.author.id)
                if ok:
                    await message.reply("You resigned the chess match.", mention_author=False)
                return

            if lowered in ("board", "chess board"):
                await send_board_to_player(bot, game, message.author.id)
                return

            if lowered in ("claim draw", "draw", "chess draw"):
                ok, info = await claim_draw_game(bot, game, message.author.id)
                if not ok:
                    await message.reply(info, mention_author=False)
                return

            ok, err = await process_dm_move(bot, game, message.author.id, message.content)
            if not ok and err:
                await message.reply(err, mention_author=False)

        self._bot = bot
        self._listener = on_dm_chess_message
        bot._chess_listener_cb = on_dm_chess_message
        bot.add_listener(on_dm_chess_message, "on_message")
        return {"status": "attached"}
