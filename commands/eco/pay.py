from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from eco.ledger import EconomyError
from eco.service import get_eco_ledger, handle_pay, parse_amount_token
from helper import build_embed, resolve_member


class PayCommand(BasePrefixCommand):
    name = "pay"
    description = "Send ArchCoins from your wallet to another member."
    usage = "pay <@user> <amount>"
    aliases = ["give", "send"]
    category = "Economy"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        if len(args) < 2:
            await ctx.reply(
                embed=build_embed("Usage", f"`{self.usage}`"),
                mention_author=False,
            )
            return

        receiver = resolve_member(ctx.guild, str(args[0]))
        if receiver is None:
            await ctx.reply(
                embed=build_embed("Member Not Found", f"Could not find member `{args[0]}`."),
                mention_author=False,
            )
            return

        try:
            amount = parse_amount_token(str(args[1]))
            if amount is None:
                raise EconomyError("Provide a specific positive amount for transfers.")
        except EconomyError as exc:
            await ctx.reply(
                embed=build_embed("Invalid Amount", str(exc)),
                mention_author=False,
            )
            return

        ledger = get_eco_ledger(self.bot)
        embed = handle_pay(ledger, ctx.guild.id, ctx.author, receiver, amount)
        await ctx.reply(embed=embed, mention_author=False)
