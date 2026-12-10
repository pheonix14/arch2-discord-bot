import discord
from discord import app_commands

from eco.service import get_eco_ledger, handle_daily
from slash import BaseSlashCommand


class DailySlashCommand(BaseSlashCommand):
    name = "daily"
    description = "Claim your daily ArchCoins reward."
    category = "Economy"

    def build_command(self) -> app_commands.Command:
        bot = self.bot
        config = self.config

        @app_commands.command(name=self.name, description=self.description)
        async def daily_callback(interaction: discord.Interaction) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            ledger = get_eco_ledger(bot)
            embed = handle_daily(ledger, interaction.guild.id, interaction.user, config)
            await interaction.response.send_message(embed=embed)

        return daily_callback
