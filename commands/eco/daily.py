from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from eco.service import get_eco_ledger, handle_daily


class DailyCommand(BasePrefixCommand):
    name = "daily"
    description = "Claim your daily ArchCoins reward."
    usage = "daily"
    category = "Economy"
    allow_dm = True

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return
        ledger = get_eco_ledger(self.bot)
        embed = handle_daily(ledger, ctx.guild.id, ctx.author, self.config)
        await self.reply_embed(ctx, embed)
