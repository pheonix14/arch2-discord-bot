from typing import Any

from discord.ext import commands

from chess.games_filter import is_channel_allowed
from chess.service import ChallengeView, get_chess_manager
from command import BasePrefixCommand
from helper import build_embed


class ChessBattleShortcutCommand(BasePrefixCommand):
    name = "cb"
    description = "Shortcut to challenge a user to real-time DM chess."
    usage = "cb @user"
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
            await ctx.reply(embed=build_embed("Chess Battle Shortcut", "`cb @user`"), mention_author=False)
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
