from typing import Any

import discord
from discord.ext import commands

from command import BasePrefixCommand
from helper import build_embed, get_preference_store, resolve_member
from profile.service import (
    build_profile_card_file,
    handle_equip_style,
    handle_set_bio,
    handle_set_nickname,
    handle_toggle_coin_hide,
)


class ProfileCommand(BasePrefixCommand):
    name = "profile"
    description = "View your PNG profile card or customize nickname, bio, style, and coin visibility."
    usage = "profile [@user | nick <name> | nick clear | bio <text> | equip <item_id> | coin hide]"
    aliases = ["p"]
    category = "Profile"
    allow_dm = True

    async def _send_card(self, ctx: commands.Context, target: Any, auto_create: bool) -> None:
        prefix = self.config.get("command_prefix", "!")
        card_file, err_embed = await build_profile_card_file(
            self.bot, ctx.guild, target, prefix, auto_create=auto_create
        )
        if err_embed is not None:
            await self.reply_embed(ctx, err_embed)
            return
        if ctx.guild is not None:
            prefs = get_preference_store(self.bot).get_prefs(ctx.guild.id, ctx.author.id, self.name)
            if prefs["dm_enabled"]:
                try:
                    await ctx.author.send(file=card_file)
                    await ctx.reply("Sent to your DMs.", mention_author=False)
                    return
                except discord.HTTPException:
                    pass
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

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        prefix = self.config.get("command_prefix", "!")
        if not args:
            await self._send_card(ctx, ctx.author, auto_create=True)
            return

        sub = str(args[0]).lower()
        if sub in ("nick", "nickname"):
            if len(args) < 2:
                await ctx.reply(
                    embed=build_embed("Usage", f"`{prefix}profile nick <name>` or `{prefix}profile nick clear`"),
                    mention_author=False,
                )
                return
            raw_nick = " ".join(str(a) for a in args[1:]).strip()
            new_nick = None if raw_nick.lower() in ("clear", "reset", "off") else raw_nick
            embed = handle_set_nickname(self.bot, ctx.guild.id, ctx.author, new_nick)
            await ctx.reply(embed=embed, mention_author=False)
            return

        if sub == "bio":
            bio_text = " ".join(str(a) for a in args[1:]).strip()
            if bio_text.lower() in ("clear", "reset"):
                bio_text = ""
            embed = handle_set_bio(self.bot, ctx.guild.id, ctx.author, bio_text)
            await ctx.reply(embed=embed, mention_author=False)
            return

        if sub in ("equip", "font", "bg", "background"):
            if len(args) < 2:
                await ctx.reply(
                    embed=build_embed("Usage", f"`{prefix}profile equip <item_id | default>`"),
                    mention_author=False,
                )
                return
            item_query = " ".join(str(a) for a in args[1:]).strip()
            embed = handle_equip_style(self.bot, ctx.guild.id, ctx.author, item_query)
            await ctx.reply(embed=embed, mention_author=False)
            return

        if sub in ("coin", "coins") and len(args) >= 2 and str(args[1]).lower() in ("hide", "toggle"):
            embed = handle_toggle_coin_hide(self.bot, ctx.guild.id, ctx.author)
            await ctx.reply(embed=embed, mention_author=False)
            return

        member = resolve_member(ctx.guild, str(args[0]))
        if member is None:
            await ctx.reply(
                embed=build_embed("Member Not Found", f"Could not find member `{args[0]}`."),
                mention_author=False,
            )
            return
        await self._send_card(ctx, member, auto_create=False)
