from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from grabber.dropper import (
    build_balance_embed,
    build_grab_status_embed,
    claim_drop,
    get_grabber_store,
)
from helper import build_embed
from profile.service import ensure_profile
from rank.rankcmd import is_rank_admin


class GrabCommand(BasePrefixCommand):
    name = "grab"
    description = "Claim a money drop using its code, check wallet, or toggle grabber (admin)."
    usage = "grab [code | start | stop | toggle]"
    aliases = ["g"]
    category = "Grabber"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        store = get_grabber_store(self.bot)
        prefix = self.config.get("command_prefix", "!")
        ensure_profile(self.bot, ctx.guild.id, ctx.author)

        if not args:
            embed = build_balance_embed(store, ctx.guild, ctx.author, prefix)
            await ctx.reply(embed=embed, mention_author=False)
            return

        token = str(args[0]).strip()
        lower = token.lower()

        if lower in ("start", "stop", "toggle"):
            if not is_rank_admin(ctx.author):
                embed = build_embed(
                    title="Permission Denied",
                    description="Manage Server or Administrator permission is required.",
                )
                await ctx.reply(embed=embed, mention_author=False)
                return

            if lower == "start":
                enabled = store.set_enabled(ctx.guild.id, True)
            elif lower == "stop":
                enabled = store.set_enabled(ctx.guild.id, False)
            else:
                enabled = store.toggle_enabled(ctx.guild.id)

            await ctx.reply(
                embed=build_grab_status_embed(ctx.guild, enabled),
                mention_author=False,
            )
            return

        _, embed = claim_drop(
            store=store,
            guild_id=ctx.guild.id,
            channel_id=ctx.channel.id,
            user=ctx.author,
            code=token,
        )
        await ctx.reply(embed=embed, mention_author=False)
