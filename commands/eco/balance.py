from typing import Any

import discord
from discord.ext import commands

from command import BasePrefixCommand
from eco.service import build_balance_embed, get_eco_ledger
from helper import build_embed, resolve_member


class BalanceCommand(BasePrefixCommand):
    name = "balance"
    description = "Check your wallet, bank, and total ArchCoins (AC)."
    usage = "balance [@user]"
    aliases = ["bal", "money", "wallet"]
    category = "Economy"
    allow_dm = True

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        target: discord.abc.User = ctx.author
        if args:
            member = resolve_member(ctx.guild, str(args[0]))
            if member is None:
                await ctx.reply(
                    embed=build_embed("Member Not Found", f"Could not find member `{args[0]}`."),
                    mention_author=False,
                )
                return
            target = member

        ledger = get_eco_ledger(self.bot)
        await self.reply_embed(ctx, build_balance_embed(ledger, ctx.guild, target))
