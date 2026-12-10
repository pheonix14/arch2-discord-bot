from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from eco.service import get_eco_ledger, handle_flip
from helper import build_embed


class FlipCommand(BasePrefixCommand):
    name = "flip"
    description = "Flip a coin (heads or tails) for a chance to win 200 to 600 AC."
    usage = "flip <heads | tails>"
    aliases = ["coinflip", "cf"]
    category = "Economy"
    allow_dm = True

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        if not args:
            await ctx.reply(embed=build_embed("Usage", f"`{self.usage}`"), mention_author=False)
            return

        ledger = get_eco_ledger(self.bot)
        embed = handle_flip(ledger, ctx.guild.id, ctx.author, str(args[0]), self.config)
        await self.reply_embed(ctx, embed)
