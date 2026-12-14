from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from eco.service import get_eco_ledger
from helper import get_active_prefix
from shop.john_the_ripper import get_rip_cooldown_seconds
from shop.service import get_shop_store
from shop.wireshark import build_tools_embed, get_wireshark_cooldown_seconds


class ToolsCommand(BasePrefixCommand):
    name = "tools"
    description = "List special shop tools (John the Ripper, Wireshark) and their commands."
    usage = "tools"
    aliases = ["tool", "toolkit"]
    category = "Tools"
    allow_dm = True

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        prefix = get_active_prefix(self.bot, ctx.guild.id)
        shop_store = get_shop_store(self.bot)
        eco_ledger = get_eco_ledger(self.bot)
        embed = build_tools_embed(
            shop_store=shop_store,
            eco_ledger=eco_ledger,
            guild=ctx.guild,
            user=ctx.author,
            prefix=prefix,
            rip_cooldown=get_rip_cooldown_seconds(self.bot),
            wireshark_cooldown=get_wireshark_cooldown_seconds(self.bot),
        )
        await self.reply_embed(ctx, embed)
