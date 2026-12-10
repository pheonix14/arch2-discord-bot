from typing import List, Optional

import discord
from discord import app_commands

from helper import build_embed
from rank.rankcmd import (
    build_rank_channel_embed,
    build_rank_channel_off_embed,
    build_rank_start_embed,
    build_rank_stop_embed,
    get_rank_store,
    is_rank_admin,
)
from slash import BaseSlashCommand


class RankAdminSlashGroup(BaseSlashCommand):
    name = "rank_admin"
    description = "Admin controls for the rank system."
    category = "Rank Admin"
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

        @group.command(name="start", description="Enable XP tracking in this server.")
        async def start_sub(interaction: discord.Interaction) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_rank_store(bot)
            embed = build_rank_start_embed(store, interaction.guild)
            await interaction.response.send_message(embed=embed)

        @group.command(name="stop", description="Disable XP tracking in this server.")
        async def stop_sub(interaction: discord.Interaction) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_rank_store(bot)
            embed = build_rank_stop_embed(store, interaction.guild)
            await interaction.response.send_message(embed=embed)

        @group.command(name="channel", description="Restrict XP tracking to specific channels.")
        @app_commands.describe(
            channel1="First allowed channel",
            channel2="Optional second allowed channel",
            channel3="Optional third allowed channel",
            channel4="Optional fourth allowed channel",
        )
        async def channel_sub(
            interaction: discord.Interaction,
            channel1: discord.TextChannel,
            channel2: Optional[discord.TextChannel] = None,
            channel3: Optional[discord.TextChannel] = None,
            channel4: Optional[discord.TextChannel] = None,
        ) -> None:
            if not await _ensure_admin(interaction):
                return
            channels: List[int] = [
                ch.id for ch in (channel1, channel2, channel3, channel4) if ch is not None
            ]
            store = get_rank_store(bot)
            embed = build_rank_channel_embed(store, interaction.guild, channels)
            await interaction.response.send_message(embed=embed)

        @group.command(name="channel_off", description="Clear channel restrictions and track all channels.")
        async def channel_off_sub(interaction: discord.Interaction) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_rank_store(bot)
            embed = build_rank_channel_off_embed(store, interaction.guild)
            await interaction.response.send_message(embed=embed)

        return group
