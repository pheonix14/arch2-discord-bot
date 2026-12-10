import discord
from discord import app_commands

from profile.service import handle_start_profile
from slash import BaseSlashCommand


class StartSlashCommand(BaseSlashCommand):
    name = "start"
    description = "Create or view your Archy 2 profile."
    category = "Core"

    def build_command(self) -> app_commands.Command:
        bot = self.bot
        prefix = self.config.get("command_prefix", "!")

        @app_commands.command(name=self.name, description=self.description)
        async def start_callback(interaction: discord.Interaction) -> None:
            embed = handle_start_profile(bot, interaction.guild, interaction.user, prefix)
            await interaction.response.send_message(embed=embed)

        return start_callback
