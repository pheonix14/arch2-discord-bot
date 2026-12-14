from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from eco.service import get_eco_ledger
from helper import get_active_prefix
from shop.service import get_shop_store
from shop.wireshark import get_wireshark_cooldown_seconds, handle_wireshark


class WiresharkCommand(BasePrefixCommand):
    name = "wireshark"
    description = "Scan up to 10 recently active users with > 0 AC (Wallet + Total)."
    usage = "wireshark"
    aliases = ["ws", "sniff"]
    category = "Tools"
    allow_dm = True

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        prefix = get_active_prefix(self.bot, ctx.guild.id)
        shop_store = get_shop_store(self.bot)
        eco_ledger = get_eco_ledger(self.bot)
        cooldown = get_wireshark_cooldown_seconds(self.bot)
        embed = handle_wireshark(
            shop_store=shop_store,
            eco_ledger=eco_ledger,
            guild=ctx.guild,
            user=ctx.author,
            cooldown_seconds=cooldown,
            prefix=prefix,
        )
        await self.reply_embed(ctx, embed)
