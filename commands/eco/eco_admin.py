from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from eco.ledger import EconomyError
from eco.service import get_eco_ledger, parse_amount_token
from helper import build_embed, resolve_member
from rank.rankcmd import is_rank_admin


class EcoAdminCommand(BasePrefixCommand):
    name = "ecoadmin"
    description = "Admin controls to give, take, or reset a member's ArchCoins."
    usage = "ecoadmin <give | take | reset> <@user> [amount]"
    category = "Economy Admin"
    admin_only = True

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        if not is_rank_admin(ctx.author):
            await ctx.reply(
                embed=build_embed("Permission Denied", "Manage Server or Administrator permission is required."),
                mention_author=False,
            )
            return

        if len(args) < 2:
            await ctx.reply(embed=build_embed("Usage", f"`{self.usage}`"), mention_author=False)
            return

        action = str(args[0]).lower()
        target = resolve_member(ctx.guild, str(args[1]))
        if target is None or target.bot:
            await ctx.reply(
                embed=build_embed("Invalid Member", "Specify a valid non-bot server member."),
                mention_author=False,
            )
            return

        ledger = get_eco_ledger(self.bot)
        if action == "reset":
            ledger.reset_account(ctx.guild.id, target.id, note=f"by:{ctx.author.id}")
            self.logger.info("Admin %s reset economy account for %s", ctx.author.id, target.id)
            await ctx.reply(
                embed=build_embed("Account Reset", f"Reset wallet and bank for {target.mention} to 0."),
                mention_author=False,
            )
            return

        if action not in ("give", "take") or len(args) < 3:
            await ctx.reply(embed=build_embed("Usage", f"`{self.usage}`"), mention_author=False)
            return

        try:
            amount = parse_amount_token(str(args[2]))
            if amount is None:
                raise EconomyError("Provide a specific positive integer amount.")
            if action == "give":
                acc = ledger.credit(
                    ctx.guild.id, target.id, amount, "admin_give", note=f"by:{ctx.author.id}"
                )
                title = "ArchCoins Added"
                desc = f"Added {amount} AC to {target.mention}."
            else:
                acc = ledger.debit(
                    ctx.guild.id, target.id, amount, "admin_take", note=f"by:{ctx.author.id}"
                )
                title = "ArchCoins Removed"
                desc = f"Removed {amount} AC from {target.mention}."
        except EconomyError as exc:
            await ctx.reply(embed=build_embed("Operation Failed", str(exc)), mention_author=False)
            return

        self.logger.info("Admin %s %s %d for %s", ctx.author.id, action, amount, target.id)
        await ctx.reply(
            embed=build_embed(
                title=title,
                description=desc,
                fields=[("Wallet", f"{acc['wallet']} AC", True), ("Bank", f"{acc['bank']} AC", True)],
            ),
            mention_author=False,
        )
