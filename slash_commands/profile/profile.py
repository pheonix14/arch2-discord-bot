from typing import Optional

import discord
from discord import app_commands

from profile.service import build_profile_card_file
from slash import BaseSlashCommand


class ProfileSlashCommand(BaseSlashCommand):
    name = "profile"
    description = "View your PNG profile card or another member's card."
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

            await interaction.response.defer()
            target = member or interaction.user
            card_file, err_embed = await build_profile_card_file(
                bot,
                interaction.guild,
                target,
                prefix,
                auto_create=(member is None),
            )
            if err_embed is not None:
                await interaction.followup.send(embed=err_embed, ephemeral=True)
                return
            await interaction.followup.send(file=card_file)

        return profile_callback
