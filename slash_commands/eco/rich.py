import discord
from discord import app_commands

from eco.service import build_rich_embed, get_eco_ledger
from slash import BaseSlashCommand


class RichSlashCommand(BaseSlashCommand):
    name = "rich"
    description = "View the top wealth leaderboard in the server."
    category = "Economy"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        async def rich_callback(interaction: discord.Interaction) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            ledger = get_eco_ledger(bot)
            await interaction.response.send_message(
                embed=build_rich_embed(ledger, interaction.guild)
            )

        return rich_callback
