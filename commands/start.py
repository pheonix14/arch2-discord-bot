from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from profile.service import handle_start_profile


class StartCommand(BasePrefixCommand):
    name = "start"
    description = "Create or view your Archy 2 profile."
    usage = "start"
    aliases = ["init"]
    category = "Core"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        prefix = self.config.get("command_prefix", "!")
        embed = handle_start_profile(self.bot, ctx.guild, ctx.author, prefix)
        await ctx.reply(embed=embed, mention_author=False)
