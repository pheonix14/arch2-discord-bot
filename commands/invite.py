from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from helper import build_invite_embed


class InviteCommand(BasePrefixCommand):
    name = "invite"
    description = "Get the minimal-permission invite link for the bot."
    usage = "invite"
    aliases = ["inv"]
    category = "Core"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        embed = build_invite_embed(self.bot)
        await ctx.reply(embed=embed, mention_author=False)
