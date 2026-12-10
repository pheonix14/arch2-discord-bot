from typing import Any

import discord
from discord.ext import commands

from command import BasePrefixCommand
from helper import build_embed, resolve_member
from profile.service import build_profile_card_file, handle_toggle_coin_hide


class ProfileCardCommand(BasePrefixCommand):
    name = "pc"
    description = "Display your PNG profile card or toggle coin visibility (`pc coin hide`)."
    usage = "pc [@user | coin hide]"
    category = "Profile"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        prefix = self.config.get("command_prefix", "!")
        if args and str(args[0]).lower() in ("coin", "coins"):
            if len(args) >= 2 and str(args[1]).lower() in ("hide", "toggle"):
                embed = handle_toggle_coin_hide(self.bot, ctx.guild.id, ctx.author)
                await ctx.reply(embed=embed, mention_author=False)
                return
            await ctx.reply(embed=build_embed("Usage", f"`{prefix}pc coin hide`"), mention_author=False)
            return

        target = ctx.author
        auto_create = True
        if args:
            member = resolve_member(ctx.guild, str(args[0]))
            if member is None:
                await ctx.reply(
                    embed=build_embed("Member Not Found", f"Could not find member `{args[0]}`."),
                    mention_author=False,
                )
                return
            target = member
            auto_create = False

        card_file, err_embed = await build_profile_card_file(
            self.bot, ctx.guild, target, prefix, auto_create=auto_create
        )
        if err_embed is not None:
            await ctx.reply(embed=err_embed, mention_author=False)
            return
        try:
            await ctx.reply(file=card_file, mention_author=False)
        except discord.Forbidden:
            await ctx.reply(
                embed=build_embed(
                    "Missing Permission",
                    "I need the `Attach Files` permission in this channel to send your PNG profile card.",
                ),
                mention_author=False,
            )
