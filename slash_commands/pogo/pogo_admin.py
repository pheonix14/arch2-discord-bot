from typing import Optional

import discord
from discord import app_commands

from helper import build_embed, extract_user_id, get_active_prefix
from pogo_link.store import PogoLinkError
from pogo_link.view import PogoSetupView
from pogo_link.watcher import (
    build_pogo_guide_embed,
    build_pogo_status_embed,
    get_pogo_store,
)
from rank.rankcmd import is_rank_admin
from slash import BaseSlashCommand


class PogoAdminSlashGroup(BaseSlashCommand):
    name = "pogo_admin"
    description = "Admin controls & real-time setup for PogoBot project rewards."
    category = "Pogo Link"
    hidden = True
    admin_only = True

    def build_command(self) -> app_commands.Group:
        bot = self.bot
        group = app_commands.Group(
            name=self.name,
            description=self.description,
            default_permissions=discord.Permissions(manage_guild=True),
        )

        async def _ensure_admin(interaction: discord.Interaction) -> bool:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return False
            if not is_rank_admin(interaction.user):
                embed = build_embed(
                    title="Permission Denied",
                    description="Manage Server or Administrator permission is required.",
                )
                await interaction.response.send_message(embed=embed, ephemeral=True)
                return False
            return True

        @group.command(name="setup", description="Open the interactive real-time PogoBot setup guide & controls.")
        async def setup_sub(interaction: discord.Interaction) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_pogo_store(bot)
            prefix = get_active_prefix(bot, interaction.guild.id)
            view = PogoSetupView(bot, interaction.guild, store, prefix)
            embed = build_pogo_guide_embed(
                interaction.guild,
                store.get_settings(interaction.guild.id),
                prefix,
                user_link=store.get_user_link(interaction.guild.id, interaction.user.id),
                link_count=len(store.list_user_links(interaction.guild.id)),
                is_admin=True,
            )
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

        @group.command(name="status", description="Show current PogoBot link settings.")
        async def status_sub(interaction: discord.Interaction) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_pogo_store(bot)
            await interaction.response.send_message(
                embed=build_pogo_status_embed(interaction.guild, store.get_settings(interaction.guild.id)),
                ephemeral=True,
            )

        @group.command(name="start", description="Enable PogoBot project rewards.")
        async def start_sub(interaction: discord.Interaction) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_pogo_store(bot)
            store.set_enabled(interaction.guild.id, True)
            await interaction.response.send_message(
                embed=build_pogo_status_embed(interaction.guild, store.get_settings(interaction.guild.id)),
                ephemeral=True,
            )

        @group.command(name="stop", description="Disable PogoBot project rewards.")
        async def stop_sub(interaction: discord.Interaction) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_pogo_store(bot)
            store.set_enabled(interaction.guild.id, False)
            await interaction.response.send_message(
                embed=build_pogo_status_embed(interaction.guild, store.get_settings(interaction.guild.id)),
                ephemeral=True,
            )

        @group.command(name="announce", description="Toggle congratulation reward embeds in chat.")
        @app_commands.describe(enabled="True to announce rewards, False to credit silently")
        async def announce_sub(interaction: discord.Interaction, enabled: bool) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_pogo_store(bot)
            store.set_announce(interaction.guild.id, enabled)
            await interaction.response.send_message(
                embed=build_pogo_status_embed(interaction.guild, store.get_settings(interaction.guild.id)),
                ephemeral=True,
            )

        @group.command(name="channel", description="Set the congratulation channel (omit to reply in PogoBot's channel).")
        @app_commands.describe(channel="Channel for congratulation embeds (leave empty for same channel)")
        async def channel_sub(
            interaction: discord.Interaction,
            channel: Optional[discord.TextChannel] = None,
        ) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_pogo_store(bot)
            store.set_announce_channel(interaction.guild.id, channel.id if channel else None)
            await interaction.response.send_message(
                embed=build_pogo_status_embed(interaction.guild, store.get_settings(interaction.guild.id)),
                ephemeral=True,
            )

        @group.command(name="reward", description="Set ArchCoins awarded per PogoBot project message.")
        @app_commands.describe(amount="Positive AC amount")
        async def reward_sub(
            interaction: discord.Interaction,
            amount: app_commands.Range[int, 1, 1000000],
        ) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_pogo_store(bot)
            store.set_reward_amount(interaction.guild.id, amount)
            await interaction.response.send_message(
                embed=build_pogo_status_embed(interaction.guild, store.get_settings(interaction.guild.id)),
                ephemeral=True,
            )

        @group.command(name="bot_id", description="Optionally lock detection to a specific PogoBot user ID.")
        @app_commands.describe(bot_id="Numeric Discord bot ID, or omit to use auto name matching")
        async def bot_id_sub(
            interaction: discord.Interaction,
            bot_id: Optional[str] = None,
        ) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_pogo_store(bot)
            if not bot_id or bot_id.strip().lower() == "auto":
                store.set_pogo_bot_id(interaction.guild.id, None)
            else:
                try:
                    uid = int(bot_id.strip())
                    if uid <= 0:
                        raise ValueError
                    store.set_pogo_bot_id(interaction.guild.id, uid)
                except ValueError:
                    await interaction.response.send_message(
                        embed=build_embed("Invalid Bot ID", "Provide a positive numeric bot user ID or `auto`."),
                        ephemeral=True,
                    )
                    return
            await interaction.response.send_message(
                embed=build_pogo_status_embed(interaction.guild, store.get_settings(interaction.guild.id)),
                ephemeral=True,
            )

        @group.command(name="link", description="Admin: Link a member to a Pogo ID.")
        @app_commands.describe(member="Discord member", pogo_id="Pogo ID (e.g. BCL-AOT-0154)")
        async def link_sub(
            interaction: discord.Interaction,
            member: discord.Member,
            pogo_id: str,
        ) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_pogo_store(bot)
            try:
                link = store.set_user_pogo_id(interaction.guild.id, member.id, pogo_id)
            except PogoLinkError as exc:
                await interaction.response.send_message(embed=build_embed("Link Failed", str(exc)), ephemeral=True)
                return
            await interaction.response.send_message(
                embed=build_embed("Pogo ID Linked", f"Linked {member.mention} to `{link['pogo_id']}`."),
                ephemeral=True,
            )

        @group.command(name="unlink", description="Admin: Unlink a member or Pogo ID.")
        @app_commands.describe(target="Pogo ID (e.g. BCL-AOT-0154) or Discord user ID")
        async def unlink_sub(interaction: discord.Interaction, target: str) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_pogo_store(bot)
            clean = target.strip()
            uid = extract_user_id(clean)
            removed = (
                store.admin_unlink(interaction.guild.id, user_id=uid)
                if uid is not None
                else store.admin_unlink(interaction.guild.id, pogo_id=clean)
            )
            msg = f"Removed {removed} Pogo ID link(s)." if removed else f"No link matched `{clean}`."
            await interaction.response.send_message(embed=build_embed("Pogo Unlink", msg), ephemeral=True)

        @group.command(name="links", description="Admin: List registered Pogo ID links.")
        async def links_sub(interaction: discord.Interaction) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_pogo_store(bot)
            links = store.list_user_links(interaction.guild.id)
            if not links:
                await interaction.response.send_message(
                    embed=build_embed("Pogo ID Links", "No members have linked a Pogo ID yet."),
                    ephemeral=True,
                )
                return
            lines = [
                f"`{lk['pogo_id']}` → <@{lk['user_id']}>"
                + (f" ({lk['pogo_name']})" if lk.get("pogo_name") else "")
                for lk in links[:25]
            ]
            await interaction.response.send_message(
                embed=build_embed(f"Pogo ID Links ({len(links)})", "\n".join(lines)),
                ephemeral=True,
            )

        return group
