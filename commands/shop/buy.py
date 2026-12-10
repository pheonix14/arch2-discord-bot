from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from eco.service import get_eco_ledger
from helper import build_embed
from shop.service import get_shop_store, handle_buy


class BuyCommand(BasePrefixCommand):
    name = "buy"
    description = "Purchase an item from the shop."
    usage = "buy <item_id> [quantity]"
    category = "Shop"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        if not args:
            await ctx.reply(embed=build_embed("Usage", f"`{self.usage}`"), mention_author=False)
            return

        quantity = 1
        item_tokens = list(args)
        if len(item_tokens) >= 2 and item_tokens[-1].isdigit():
            quantity = int(item_tokens.pop())

        item_query = " ".join(item_tokens)
        shop_store = get_shop_store(self.bot)
        eco_ledger = get_eco_ledger(self.bot)
        embed = handle_buy(shop_store, eco_ledger, ctx.guild.id, ctx.author, item_query, quantity)
        await ctx.reply(embed=embed, mention_author=False)
