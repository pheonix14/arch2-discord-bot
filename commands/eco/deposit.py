from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from eco.ledger import EconomyError
from eco.service import get_eco_ledger, handle_deposit, parse_amount_token
from helper import build_embed


class DepositCommand(BasePrefixCommand):
    name = "deposit"
    description = "Deposit ArchCoins from your wallet into your bank."
    usage = "deposit <amount | all>"
    aliases = ["dep"]
    category = "Economy"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        if not args:
            await ctx.reply(
                embed=build_embed("Usage", f"`{self.usage}`"),
                mention_author=False,
            )
            return

        try:
            amount = parse_amount_token(str(args[0]))
        except EconomyError as exc:
            await ctx.reply(
                embed=build_embed("Invalid Amount", str(exc)),
                mention_author=False,
            )
            return

        ledger = get_eco_ledger(self.bot)
        embed = handle_deposit(ledger, ctx.guild.id, ctx.author, amount)
        await ctx.reply(embed=embed, mention_author=False)
