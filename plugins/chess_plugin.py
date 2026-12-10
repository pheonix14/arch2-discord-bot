from typing import Any, Dict

import discord

from chess.ranks import record_chess_result
from chess.service import (
    broadcast_game_state,
    get_chess_manager,
    process_dm_move,
    send_board_to_player,
)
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

            lowered = message.content.strip().lower()
            if lowered in ("resign", "chess resign"):
                winner_id = game.opponent_id(message.author.id)
                manager.end_game(game)
                record_chess_result(game.white_id, game.black_id, winner_id=winner_id)
                await message.reply("You resigned the chess match.", mention_author=False)
                await broadcast_game_state(
                    bot,
                    game,
                    status_note=f"**<@{message.author.id}> resigned. <@{winner_id}> wins!**",
                )
                return

            if lowered in ("board", "chess board"):
                await send_board_to_player(bot, game, message.author.id)
                return

            ok, err = await process_dm_move(bot, game, message.author.id, message.content)
            if not ok and err:
                await message.reply(err, mention_author=False)

        self._bot = bot
        self._listener = on_dm_chess_message
        bot._chess_listener_cb = on_dm_chess_message
        bot.add_listener(on_dm_chess_message, "on_message")
        return {"status": "attached"}
