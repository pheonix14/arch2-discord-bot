from typing import Any

import discord
from discord.ext import commands

from command import BasePrefixCommand
from helper import (
    build_admin_help_embed,
    build_help_embed,
    get_active_prefix,
    is_guild_admin,
)


class HelpCommand(BasePrefixCommand):
    name = "help"
    description = "List all commands or view details for a specific command."
    usage = "help [command]"
    aliases = ["h"]
    category = "Core"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        query = args[0] if args else None
        guild_id = ctx.guild.id if ctx.guild else None
        prefix = get_active_prefix(self.bot, guild_id)
        command_manager = getattr(self.bot, "command_manager", None)
        slash_manager = getattr(self.bot, "slash_manager", None)
        admin = is_guild_admin(ctx.author)

        embed = build_help_embed(
            bot=self.bot,
            prefix=prefix,
            command_manager=command_manager,
            slash_manager=slash_manager,
            query=query,
            is_admin=admin,
        )
        await ctx.reply(embed=embed, mention_author=False)

        if admin and query is None:
            admin_embed = build_admin_help_embed(
                bot=self.bot,
                prefix=prefix,
                command_manager=command_manager,
                slash_manager=slash_manager,
            )
            try:
                await ctx.author.send(embed=admin_embed)
            except discord.HTTPException:
                await ctx.reply(
                    "Could not DM admin commands. Enable DMs from server members to receive them.",
                    mention_author=False,
                )
