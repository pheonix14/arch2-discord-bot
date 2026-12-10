from typing import Any

import discord
from discord.ext import commands

from chess.games_filter import is_channel_allowed
from chess.ranks import get_weekly_leaderboard, record_chess_result
from chess.service import (
    ChallengeView,
    broadcast_game_state,
    get_chess_manager,
    process_dm_move,
    send_board_to_player,
)
from command import BasePrefixCommand
from helper import build_embed


class ChessCommand(BasePrefixCommand):
    name = "chess"
    description = "Play real-time chess through DMs."
    usage = "chess solo [easy|medium|hard] | chess challenge @user | chess move <move> | chess board | chess resign | chess rank"
    category = "Chess"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if not args:
            await ctx.reply(embed=build_embed("Chess Usage", f"`{self.usage}`"), mention_author=False)
            return

        sub = str(args[0]).lower()
        manager = get_chess_manager(self.bot)

        if sub in ("rank", "ranks", "leaderboard", "lb"):
            wk, entries = get_weekly_leaderboard(limit=10)
            if not entries:
                await ctx.reply(
                    embed=build_embed(f"Weekly Chess Ranks ({wk})", "No chess games recorded this week yet."),
                    mention_author=False,
                )
                return
            lines = [
                f"**#{i + 1}** <@{uid}> — **{s['points']} pts** (`{s['wins']}W / {s['draws']}D / {s['losses']}L`)"
                for i, (uid, s) in enumerate(entries)
            ]
            await ctx.reply(embed=build_embed(f"Weekly Chess Ranks ({wk})", "\n".join(lines)), mention_author=False)
            return

        if sub in ("solo", "ai", "bot"):
            if ctx.guild and not is_channel_allowed(ctx.guild.id, "chess", ctx.channel.id):
                await ctx.reply(
                    embed=build_embed("Channel Restricted", "Chess commands are not enabled in this channel."),
                    mention_author=False,
                )
                return
            if manager.get_game(ctx.author.id):
                await ctx.reply("You are already in an active chess match.", mention_author=False)
                return
            difficulty = str(args[1]).lower() if len(args) > 1 else "medium"
            if difficulty not in ("easy", "medium", "hard"):
                difficulty = "medium"
            game = manager.create_solo_game(
                ctx.author.id,
                difficulty=difficulty,
                guild_channel_id=ctx.channel.id if ctx.guild else None,
            )
            await ctx.reply(
                embed=build_embed(
                    "Solo Chess Started!",
                    f"Playing against **Archy AI ({difficulty.title()})**.\nCheck your DMs to play in real time!",
                ),
                mention_author=False,
            )
            await broadcast_game_state(
                self.bot,
                game,
                status_note=f"Solo match vs Archy AI ({difficulty.title()})! You are White.",
            )
            return

        bot_id = self.bot.user.id if self.bot.user else None
        mentions = [m for m in ctx.message.mentions if m.id != bot_id]

        if sub in ("challenge", "play") or mentions:
            if ctx.guild and not is_channel_allowed(ctx.guild.id, "chess", ctx.channel.id):
                await ctx.reply(
                    embed=build_embed("Channel Restricted", "Chess commands are not enabled in this channel."),
                    mention_author=False,
                )
                return
            if not mentions:
                await ctx.reply(embed=build_embed("Chess Usage", "`chess challenge @user`"), mention_author=False)
                return
            opponent = mentions[0]
            if opponent.bot or opponent.id == ctx.author.id:
                await ctx.reply(
                    embed=build_embed("Chess Challenge", "You must challenge another human player."),
                    mention_author=False,
                )
                return
            if manager.get_game(ctx.author.id) or manager.get_game(opponent.id):
                await ctx.reply(
                    embed=build_embed("Chess Challenge", "One of you is already in an active chess match."),
                    mention_author=False,
                )
                return

            view = ChallengeView(
                bot=self.bot,
                challenger_id=ctx.author.id,
                opponent_id=opponent.id,
                guild_channel_id=ctx.channel.id if ctx.guild else None,
            )
            await ctx.reply(
                embed=build_embed(
                    "Chess Challenge",
                    f"{opponent.mention}, {ctx.author.mention} challenges you to a real-time DM chess match!",
                ),
                view=view,
                mention_author=False,
            )
            return

        game = manager.get_game(ctx.author.id)
        if game is None or game.finished:
            await ctx.reply("You are not in an active chess game.", mention_author=False)
            return

        if sub == "move":
            move_text = " ".join(str(a) for a in args[1:]).strip()
            if not move_text:
                await ctx.reply("Usage: `chess move <move>` (e.g. `chess move e4`)", mention_author=False)
                return
            ok, err = await process_dm_move(self.bot, game, ctx.author.id, move_text)
            if not ok and err:
                await ctx.reply(err, mention_author=False)
            return

        if sub == "board":
            sent = await send_board_to_player(self.bot, game, ctx.author.id)
            if not sent:
                await ctx.reply("Could not DM you. Please enable DMs.", mention_author=False)
            return

        if sub == "resign":
            winner_id = game.opponent_id(ctx.author.id)
            manager.end_game(game)
            record_chess_result(game.white_id, game.black_id, winner_id=winner_id)
            await ctx.reply("You resigned the chess match.", mention_author=False)
            await broadcast_game_state(
                self.bot,
                game,
                status_note=f"**<@{ctx.author.id}> resigned. <@{winner_id}> wins!**",
            )
            return

        await ctx.reply(embed=build_embed("Chess Usage", f"`{self.usage}`"), mention_author=False)
