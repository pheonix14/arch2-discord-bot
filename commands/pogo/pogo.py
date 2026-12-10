from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from helper import build_embed
from pogo_link.watcher import build_pogo_status_embed, get_pogo_store
from rank.rankcmd import is_rank_admin


class PogoCommand(BasePrefixCommand):
    name = "pogo"
    description = "View or configure PogoBot project reward linking."
    usage = "pogo [start | stop | reward <amount> | bot <bot_id>]"
    aliases = ["pogolink"]
    category = "Pogo Link"
    hidden = True
    admin_only = True

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        if not is_rank_admin(ctx.author):
            return

        store = get_pogo_store(self.bot)
        if not args:
            settings = store.get_settings(ctx.guild.id)
            await ctx.reply(
                embed=build_pogo_status_embed(ctx.guild, settings),
                mention_author=False,
            )
            return

        sub = str(args[0]).lower()
        if sub == "start":
            store.set_enabled(ctx.guild.id, True)
            await ctx.reply(
                embed=build_pogo_status_embed(ctx.guild, store.get_settings(ctx.guild.id)),
                mention_author=False,
            )
            return

        if sub == "stop":
            store.set_enabled(ctx.guild.id, False)
            await ctx.reply(
                embed=build_pogo_status_embed(ctx.guild, store.get_settings(ctx.guild.id)),
                mention_author=False,
            )
            return

        if sub == "reward" and len(args) >= 2:
            try:
                amount = int(args[1])
                if amount <= 0:
                    raise ValueError
            except ValueError:
                await ctx.reply(
                    embed=build_embed("Invalid Amount", "Provide a positive whole number."),
                    mention_author=False,
                )
                return
            store.set_reward_amount(ctx.guild.id, amount)
            await ctx.reply(
                embed=build_pogo_status_embed(ctx.guild, store.get_settings(ctx.guild.id)),
                mention_author=False,
            )
            return

        if sub == "bot" and len(args) >= 2:
            raw_id = str(args[1]).strip()
            if raw_id.lower() == "auto":
                store.set_pogo_bot_id(ctx.guild.id, None)
            else:
                try:
                    store.set_pogo_bot_id(ctx.guild.id, int(raw_id))
                except ValueError:
                    await ctx.reply(
                        embed=build_embed("Invalid Bot ID", "Provide a numeric bot user ID or `auto`."),
                        mention_author=False,
                    )
                    return
            await ctx.reply(
                embed=build_pogo_status_embed(ctx.guild, store.get_settings(ctx.guild.id)),
                mention_author=False,
            )
            return

        await ctx.reply(
            embed=build_embed("Usage", f"`{self.usage}`"),
            mention_author=False,
        )
