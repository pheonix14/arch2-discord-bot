from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from helper import get_active_prefix
from pogo_link.watcher import get_pogo_store, handle_pogoidset


class PogoIdSetCommand(BasePrefixCommand):
    name = "pogoidset"
    description = "Link your Pogo Member ID (e.g. BCL-AOT-0154) to your Discord account."
    usage = "pogoidset <pogo_id | clear>"
    aliases = ["setpogoid", "pogoid"]
    category = "Pogo Link"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        store = get_pogo_store(self.bot)
        prefix = get_active_prefix(self.bot, ctx.guild.id)
        raw_id = str(args[0]).strip() if len(args) >= 1 else None
        raw_name = " ".join(str(a) for a in args[1:]).strip() if len(args) >= 2 else None
        embed = handle_pogoidset(store, ctx.guild, ctx.author, prefix, raw_id, raw_name)
        await ctx.reply(embed=embed, mention_author=False)
