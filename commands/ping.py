from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from helper import build_ping_embed


class PingCommand(BasePrefixCommand):
    name = "ping"
    description = "Check gateway latency and bot uptime."
    usage = "ping"
    aliases = ["latency"]
    category = "Utility"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        start_time = getattr(self.bot, "start_time", 0.0)
        embed = build_ping_embed(self.bot, start_time)
        await ctx.reply(embed=embed, mention_author=False)
