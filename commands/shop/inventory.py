from typing import Any

import discord
from discord.ext import commands

from command import BasePrefixCommand
from helper import build_embed, resolve_member
from shop.service import build_inventory_embed, get_shop_store


class InventoryCommand(BasePrefixCommand):
    name = "inventory"
    description = "View your owned shop items or another member's inventory."
    usage = "inventory [@user]"
    aliases = ["bag", "items"]
    category = "Shop"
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

        shop_store = get_shop_store(self.bot)
        await self.reply_embed(ctx, build_inventory_embed(shop_store, ctx.guild, target))
