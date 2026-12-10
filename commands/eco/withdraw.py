from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from eco.ledger import EconomyError
from eco.service import get_eco_ledger, handle_withdraw, parse_amount_token
from helper import build_embed


class WithdrawCommand(BasePrefixCommand):
    name = "withdraw"
    description = "Withdraw ArchCoins from your bank to your wallet."
    usage = "withdraw <amount | all>"
    aliases = ["with"]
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
        embed = handle_withdraw(ledger, ctx.guild.id, ctx.author, amount)
        await ctx.reply(embed=embed, mention_author=False)
