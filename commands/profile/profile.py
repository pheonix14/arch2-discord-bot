from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from helper import build_embed, resolve_member
from profile.service import (
    build_profile_embed,
    handle_equip_style,
    handle_set_bio,
    handle_set_nickname,
)


class ProfileCommand(BasePrefixCommand):
    name = "profile"
    description = "View or customize your profile (nickname, bio, font, background)."
    usage = "profile [@user | nick <name> | nick clear | bio <text> | equip <item_id>]"
    aliases = ["p"]
    category = "Profile"
    allow_dm = True

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        prefix = self.config.get("command_prefix", "!")
        if not args:
            await self.reply_embed(
                ctx, build_profile_embed(self.bot, ctx.guild, ctx.author, prefix)
            )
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

        member = resolve_member(ctx.guild, str(args[0]))
        if member is None:
            await ctx.reply(
                embed=build_embed("Member Not Found", f"Could not find member `{args[0]}`."),
                mention_author=False,
            )
            return
        await ctx.reply(
            embed=build_profile_embed(self.bot, ctx.guild, member, prefix),
            mention_author=False,
        )
