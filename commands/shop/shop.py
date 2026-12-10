from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from shop.view import ShopView


class ShopCommand(BasePrefixCommand):
    name = "shop"
    description = "Browse and buy fonts, backgrounds, and items with interactive buttons."
    usage = "shop [all | font | background | secret]"
    aliases = ["store"]
    category = "Shop"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        prefix = self.config.get("command_prefix", "!")
        category = "all"
        if args:
            arg = str(args[0]).lower()
            if arg in ("font", "fonts"):
                category = "font"
            elif arg in ("bg", "background", "backgrounds"):
                category = "background"
            elif arg in ("secret", "secrets"):
                category = "secret"

        view = ShopView(
            bot=self.bot,
            guild=ctx.guild,
            user_id=ctx.author.id,
            prefix=prefix,
            category=category,
        )
        await ctx.reply(embed=view.build_current_embed(), view=view, mention_author=False)
