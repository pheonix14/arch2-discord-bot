import re
from typing import Any, List

import discord
from discord.ext import commands

from command import BasePrefixCommand
from helper import build_embed, resolve_member
from rank.rankcmd import (
    build_period_embed,
    build_rank_channel_embed,
    build_rank_channel_off_embed,
    build_rank_start_embed,
    build_rank_stop_embed,
    build_user_rank_embed,
    get_rank_store,
    is_rank_admin,
)


def _resolve_channels(guild: discord.Guild, raw_tokens: List[str]) -> List[int]:
    resolved: List[int] = []
    for token in raw_tokens:
        match = re.match(r"^<#(\d+)>$", token) or re.match(r"^(\d+)$", token)
        if match:
            ch = guild.get_channel(int(match.group(1)))
            if ch is not None:
                resolved.append(ch.id)
            continue
        clean_name = token.lstrip("#").lower()
        ch = discord.utils.find(lambda c: c.name.lower() == clean_name, guild.text_channels)
        if ch is not None:
            resolved.append(ch.id)
    return resolved


class RankCommand(BasePrefixCommand):
    name = "rank"
    description = "View rank, toggle rank mute, or configure ranking (admin)."
    usage = "rank [@user | mute | start | stop | channel #ch1 #ch2 | channel off]"
    aliases = ["r"]
    category = "Rank"
    allow_dm = True

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        store = get_rank_store(self.bot)
        sub = str(args[0]).lower() if args else ""

        if sub in ("week", "weekly"):
            await self.reply_embed(ctx, build_period_embed("week", store, ctx.guild))
            return

        if sub in ("month", "monthly"):
            await self.reply_embed(ctx, build_period_embed("month", store, ctx.guild))
            return

        if sub in ("year", "yearly"):
            await self.reply_embed(ctx, build_period_embed("year", store, ctx.guild))
            return

        if sub in ("start", "stop", "channel"):
            if not is_rank_admin(ctx.author):
                embed = build_embed(
                    title="Permission Denied",
                    description="Manage Server or Administrator permission is required.",
                )
                await ctx.reply(embed=embed, mention_author=False)
                return

            if sub == "start":
                await ctx.reply(embed=build_rank_start_embed(store, ctx.guild), mention_author=False)
                return

            if sub == "stop":
                await ctx.reply(embed=build_rank_stop_embed(store, ctx.guild), mention_author=False)
                return

            channel_args = [str(a) for a in args[1:]]
            if not channel_args:
                embed = build_embed(
                    title="Usage",
                    description="Provide channels (`rank channel #ch1 #ch2`) or `rank channel off`.",
                )
                await ctx.reply(embed=embed, mention_author=False)
                return

            if channel_args[0].lower() == "off":
                await ctx.reply(embed=build_rank_channel_off_embed(store, ctx.guild), mention_author=False)
                return

            channel_ids = _resolve_channels(ctx.guild, channel_args)
            if not channel_ids:
                embed = build_embed(
                    title="No Valid Channels",
                    description="Could not match any text channels in this server.",
                )
                await ctx.reply(embed=embed, mention_author=False)
                return

            await ctx.reply(
                embed=build_rank_channel_embed(store, ctx.guild, channel_ids),
                mention_author=False,
            )
            return

        target: discord.abc.User = ctx.author
        if args:
            resolved_member = resolve_member(ctx.guild, str(args[0]))
            if resolved_member is None:
                embed = build_embed(
                    title="Member Not Found",
                    description=f"Could not find member `{args[0]}`.",
                )
                await ctx.reply(embed=embed, mention_author=False)
                return
            target = resolved_member

        embed = build_user_rank_embed(store, ctx.guild, target)
        await self.reply_embed(ctx, embed)
