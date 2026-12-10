from typing import Optional

import discord
from discord import app_commands

from helper import build_embed
from pogo_link.watcher import build_pogo_status_embed, get_pogo_store
from rank.rankcmd import is_rank_admin
from slash import BaseSlashCommand


class PogoAdminSlashGroup(BaseSlashCommand):
    name = "pogo_admin"
    description = "Admin controls for PogoBot project rewards."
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
            if not bot_id:
                store.set_pogo_bot_id(interaction.guild.id, None)
            else:
                try:
                    store.set_pogo_bot_id(interaction.guild.id, int(bot_id.strip()))
                except ValueError:
                    await interaction.response.send_message(
                        embed=build_embed("Invalid Bot ID", "Provide a numeric bot user ID."),
                        ephemeral=True,
                    )
                    return
            await interaction.response.send_message(
                embed=build_pogo_status_embed(interaction.guild, store.get_settings(interaction.guild.id)),
                ephemeral=True,
            )

        return group
