from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from helper import build_embed, extract_user_id, get_active_prefix, resolve_member_or_fetch
from pogo_link.store import PogoLinkError
from pogo_link.view import PogoSetupView
from pogo_link.watcher import (
    build_pogo_guide_embed,
    build_pogo_status_embed,
    get_pogo_store,
)
from rank.rankcmd import is_rank_admin


class PogoCommand(BasePrefixCommand):
    name = "pogo"
    description = "View PogoBot reward setup guide or configure Pogo Link (admin)."
    usage = (
        "pogo [guide | start | stop | announce <on|off> | channel <#ch|same> | "
        "reward <amount> | bot <bot_id|auto> | link @user <pogo_id> | unlink <@user|pogo_id> | links]"
    )
    aliases = ["pogolink"]
    category = "Pogo Link"
    hidden = False
    admin_only = False

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        store = get_pogo_store(self.bot)
        prefix = get_active_prefix(self.bot, ctx.guild.id)
        is_admin = is_rank_admin(ctx.author)

        if not args or str(args[0]).lower() in ("guide", "setup", "help"):
            settings = store.get_settings(ctx.guild.id)
            user_link = store.get_user_link(ctx.guild.id, ctx.author.id)
            links_count = len(store.list_user_links(ctx.guild.id))
            embed = build_pogo_guide_embed(
                ctx.guild,
                settings,
                prefix,
                user_link=user_link,
                link_count=links_count,
                is_admin=is_admin,
            )
            if is_admin:
                view = PogoSetupView(self.bot, ctx.guild, store, prefix)
                await ctx.reply(embed=embed, view=view, mention_author=False)
            else:
                await ctx.reply(embed=embed, mention_author=False)
            return

        if not is_admin:
            await ctx.reply(
                embed=build_embed(
                    "Permission Denied",
                    "Manage Server or Administrator permission is required to modify Pogo Link settings.",
                ),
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

        if sub == "announce" and len(args) >= 2:
            val = str(args[1]).strip().lower()
            if val in ("on", "true", "enable", "enabled", "1"):
                store.set_announce(ctx.guild.id, True)
            elif val in ("off", "false", "disable", "disabled", "0"):
                store.set_announce(ctx.guild.id, False)
            else:
                await ctx.reply(
                    embed=build_embed("Usage", f"`{prefix}pogo announce <on|off>`"),
                    mention_author=False,
                )
                return
            await ctx.reply(
                embed=build_pogo_status_embed(ctx.guild, store.get_settings(ctx.guild.id)),
                mention_author=False,
            )
            return

        if sub == "channel":
            if len(args) >= 2 and str(args[1]).strip().lower() in ("same", "off", "clear", "reset"):
                store.set_announce_channel(ctx.guild.id, None)
            elif ctx.message.channel_mentions:
                store.set_announce_channel(ctx.guild.id, ctx.message.channel_mentions[0].id)
            elif len(args) >= 2 and str(args[1]).strip().isdigit():
                ch = ctx.guild.get_channel(int(str(args[1]).strip()))
                if ch is None:
                    await ctx.reply(
                        embed=build_embed("Channel Not Found", "Provide a valid channel in this server."),
                        mention_author=False,
                    )
                    return
                store.set_announce_channel(ctx.guild.id, ch.id)
            else:
                store.set_announce_channel(ctx.guild.id, ctx.channel.id)
            await ctx.reply(
                embed=build_pogo_status_embed(ctx.guild, store.get_settings(ctx.guild.id)),
                mention_author=False,
            )
            return

        if sub == "reward" and len(args) >= 2:
            try:
                amount = int(args[1])
                if amount <= 0 or amount > 1_000_000:
                    raise ValueError
            except ValueError:
                await ctx.reply(
                    embed=build_embed("Invalid Amount", "Provide a whole number between 1 and 1,000,000."),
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
                    bot_uid = int(raw_id)
                    if bot_uid <= 0:
                        raise ValueError
                    store.set_pogo_bot_id(ctx.guild.id, bot_uid)
                except ValueError:
                    await ctx.reply(
                        embed=build_embed("Invalid Bot ID", "Provide a positive numeric bot user ID or `auto`."),
                        mention_author=False,
                    )
                    return
            await ctx.reply(
                embed=build_pogo_status_embed(ctx.guild, store.get_settings(ctx.guild.id)),
                mention_author=False,
            )
            return

        if sub == "link" and len(args) >= 3:
            raw_member = str(args[1]).strip()
            member = await resolve_member_or_fetch(
                ctx.guild,
                raw_member,
                mentions=getattr(getattr(ctx, "message", None), "mentions", ()),
                bot_id=getattr(getattr(self.bot, "user", None), "id", None),
            )
            target_uid = member.id if member is not None else extract_user_id(raw_member)
            if target_uid is None:
                await ctx.reply(
                    embed=build_embed("Member Not Found", f"Could not find `{args[1]}`."),
                    mention_author=False,
                )
                return
            pogo_id = str(args[2]).strip()
            pogo_name = " ".join(str(a) for a in args[3:]).strip() if len(args) > 3 else None
            try:
                link = store.set_user_pogo_id(ctx.guild.id, target_uid, pogo_id, pogo_name=pogo_name)
            except PogoLinkError as exc:
                await ctx.reply(embed=build_embed("Link Failed", str(exc)), mention_author=False)
                return
            target_mention = member.mention if member is not None else f"<@{target_uid}>"
            await ctx.reply(
                embed=build_embed(
                    "Pogo ID Linked",
                    f"Linked {target_mention} to `{link['pogo_id']}`.",
                ),
                mention_author=False,
            )
            return

        if sub == "unlink" and len(args) >= 2:
            token = str(args[1]).strip()
            member = await resolve_member_or_fetch(
                ctx.guild,
                token,
                mentions=getattr(getattr(ctx, "message", None), "mentions", ()),
                bot_id=getattr(getattr(self.bot, "user", None), "id", None),
            )
            uid = member.id if member is not None else extract_user_id(token)
            removed = (
                store.admin_unlink(ctx.guild.id, user_id=uid)
                if uid is not None
                else store.admin_unlink(ctx.guild.id, pogo_id=token)
            )
            msg = (
                f"Removed {removed} Pogo ID link(s)."
                if removed
                else f"No Pogo ID link found for `{token}`."
            )
            await ctx.reply(embed=build_embed("Pogo Unlink", msg), mention_author=False)
            return

        if sub == "links":
            links = store.list_user_links(ctx.guild.id)
            if not links:
                await ctx.reply(
                    embed=build_embed("Pogo ID Links", "No members have linked a Pogo ID yet."),
                    mention_author=False,
                )
                return
            lines = [
                f"`{lk['pogo_id']}` → <@{lk['user_id']}>"
                + (f" ({lk['pogo_name']})" if lk.get("pogo_name") else "")
                for lk in links[:25]
            ]
            await ctx.reply(
                embed=build_embed(f"Pogo ID Links ({len(links)})", "\n".join(lines)),
                mention_author=False,
            )
            return

        await ctx.reply(
            embed=build_embed("Usage", f"`{prefix}{self.usage}`"),
            mention_author=False,
        )
