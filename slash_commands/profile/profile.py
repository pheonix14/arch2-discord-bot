from typing import Optional

import discord
from discord import app_commands

from profile.service import build_profile_embed
from slash import BaseSlashCommand


class ProfileSlashCommand(BaseSlashCommand):
    name = "profile"
    description = "View your Archy 2 profile or another member's profile."
    category = "Profile"

    def build_command(self) -> app_commands.Command:
        bot = self.bot
        prefix = self.config.get("command_prefix", "!")

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(member="Optional member to inspect")
        async def profile_callback(
            interaction: discord.Interaction,
            member: Optional[discord.Member] = None,
        ) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            target = member or interaction.user
            embed = build_profile_embed(bot, interaction.guild, target, prefix)
            await interaction.response.send_message(embed=embed)

        return profile_callback
