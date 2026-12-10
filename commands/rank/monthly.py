from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from rank.rankcmd import build_period_embed, get_rank_store


class MonthlyCommand(BasePrefixCommand):
    name = "monthly"
    description = "Show the monthly XP leaderboard."
    usage = "monthly"
    aliases = ["month"]
    category = "Rank"
    allow_dm = True

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return
        store = get_rank_store(self.bot)
        await self.reply_embed(ctx, build_period_embed("month", store, ctx.guild))
