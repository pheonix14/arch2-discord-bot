from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from pagination import get_paginator


class PrevPageCommand(BasePrefixCommand):
    name = "pr"
    description = "Go to the previous page/item in your active menu."
    usage = "pr"
    category = "General"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        paginator = get_paginator(ctx.author.id)
        if paginator is None or not hasattr(paginator, "prev_page"):
            await ctx.reply("No active paginated menu found.", mention_author=False)
            return
        await paginator.prev_page()
