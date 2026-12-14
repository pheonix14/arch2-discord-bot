from typing import Any

from discord.ext import commands

from chess.games_filter import is_channel_allowed
from chess.service import (
    ChallengeView,
    build_challenge_embed,
    extract_challenge_time_limit,
    get_chess_manager,
)
from command import BasePrefixCommand
from helper import build_embed


class ChessBattleShortcutCommand(BasePrefixCommand):
    name = "cb"
    description = "Shortcut to challenge a user to real-time DM chess."
    usage = "cb @user [3m|5m|10m|15m|30m|none]"
    category = "Chess"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild and not is_channel_allowed(ctx.guild.id, "chess", ctx.channel.id):
            await ctx.reply(
                embed=build_embed("Channel Restricted", "Chess commands are not enabled in this channel."),
                mention_author=False,
            )
            return

        bot_id = self.bot.user.id if self.bot.user else None
        mentions = [m for m in ctx.message.mentions if m.id != bot_id]
        if not mentions:
            await ctx.reply(embed=build_embed("Chess Battle Shortcut", f"`{self.usage}`"), mention_author=False)
            return

        opponent = mentions[0]
        if opponent.bot or opponent.id == ctx.author.id:
            await ctx.reply(
                embed=build_embed("Chess Challenge", "You must challenge another human player."),
                mention_author=False,
            )
            return

        manager = get_chess_manager(self.bot)
        if manager.get_game(ctx.author.id) or manager.get_game(opponent.id):
            await ctx.reply(
                embed=build_embed("Chess Challenge", "One of you is already in an active chess match."),
                mention_author=False,
            )
            return

        try:
            time_limit_seconds = extract_challenge_time_limit(args)
        except ValueError as exc:
            await ctx.reply(embed=build_embed("Invalid Time Limit", str(exc)), mention_author=False)
            return

        view = ChallengeView(
            bot=self.bot,
            challenger_id=ctx.author.id,
            opponent_id=opponent.id,
            guild_channel_id=ctx.channel.id if ctx.guild else None,
            time_limit_seconds=time_limit_seconds,
        )
        await ctx.reply(
            embed=build_challenge_embed(ctx.author.id, opponent.id, time_limit_seconds),
            view=view,
            mention_author=False,
        )
