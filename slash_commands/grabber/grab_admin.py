import discord
from discord import app_commands

from grabber.dropper import build_grab_status_embed, get_grabber_store
from helper import build_embed
from rank.rankcmd import is_rank_admin
from slash import BaseSlashCommand


class GrabAdminSlashGroup(BaseSlashCommand):
    name = "grab_admin"
    description = "Admin controls for random money drops."
    category = "Grabber Admin"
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

        @group.command(name="start", description="Enable random money drops in this server.")
        async def start_sub(interaction: discord.Interaction) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_grabber_store(bot)
            enabled = store.set_enabled(interaction.guild.id, True)
            await interaction.response.send_message(
                embed=build_grab_status_embed(interaction.guild, enabled)
            )

        @group.command(name="stop", description="Disable random money drops in this server.")
        async def stop_sub(interaction: discord.Interaction) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_grabber_store(bot)
            enabled = store.set_enabled(interaction.guild.id, False)
            await interaction.response.send_message(
                embed=build_grab_status_embed(interaction.guild, enabled)
            )

        @group.command(name="toggle", description="Toggle random money drops on or off.")
        async def toggle_sub(interaction: discord.Interaction) -> None:
            if not await _ensure_admin(interaction):
                return
            store = get_grabber_store(bot)
            enabled = store.toggle_enabled(interaction.guild.id)
            await interaction.response.send_message(
                embed=build_grab_status_embed(interaction.guild, enabled)
            )

        return group
