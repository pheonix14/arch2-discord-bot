from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from helper import build_embed, get_active_prefix, get_preference_store
from rank.rankcmd import is_rank_admin


class PrefixCommand(BasePrefixCommand):
    name = "prefix"
    description = "View or set a custom command prefix for this server."
    usage = "prefix [new_prefix | reset]"
    category = "Core"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        current = get_active_prefix(self.bot, ctx.guild.id)
        if not args:
            await ctx.reply(
                embed=build_embed(
                    title="Server Prefixes",
                    description=(
                        f"Custom prefix: `{current}`\n"
                        "You can also use `archy <command>` or mention the bot (`@Archy <command>`)."
                    ),
                ),
                mention_author=False,
            )
            return

        if not is_rank_admin(ctx.author):
            await ctx.reply(
                embed=build_embed("Permission Denied", "Manage Server or Administrator permission is required."),
                mention_author=False,
            )
            return

        raw = str(args[0]).strip()
        prefs = get_preference_store(self.bot)
        if raw.lower() == "reset":
            prefs.reset_guild_prefix(ctx.guild.id)
            default_prefix = self.config.get("command_prefix", "!")
            await ctx.reply(
                embed=build_embed(
                    "Prefix Reset",
                    f"Server prefix reset to `{default_prefix}`. `archy ` and bot mentions remain active.",
                ),
                mention_author=False,
            )
            return

        try:
            new_prefix = prefs.set_guild_prefix(ctx.guild.id, raw)
        except ValueError as exc:
            await ctx.reply(embed=build_embed("Invalid Prefix", str(exc)), mention_author=False)
            return

        await ctx.reply(
            embed=build_embed(
                "Prefix Updated",
                f"Server prefix set to `{new_prefix}`. `archy ` and bot mentions also remain active.",
            ),
            mention_author=False,
        )
