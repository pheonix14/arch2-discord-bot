from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from eco.service import build_rich_embed, get_eco_ledger


class RichCommand(BasePrefixCommand):
    name = "rich"
    description = "View the top wealth leaderboard in the server."
    usage = "rich"
    aliases = ["ecotop", "baltop"]
    category = "Economy"
    allow_dm = True

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return
        ledger = get_eco_ledger(self.bot)
        await self.reply_embed(ctx, build_rich_embed(ledger, ctx.guild))
