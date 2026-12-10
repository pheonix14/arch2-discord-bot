from typing import Literal

import discord
from discord import app_commands

from eco.service import get_eco_ledger, handle_flip
from slash import BaseSlashCommand


class FlipSlashCommand(BaseSlashCommand):
    name = "flip"
    description = "Flip a coin (heads or tails) for a chance to win 200 to 600 AC."
    category = "Economy"

    def build_command(self) -> app_commands.Command:
        bot = self.bot
        config = self.config

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(choice="Choose heads or tails")
        async def flip_callback(
            interaction: discord.Interaction,
            choice: Literal["heads", "tails"],
        ) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            ledger = get_eco_ledger(bot)
            embed = handle_flip(ledger, interaction.guild.id, interaction.user, choice, config)
            await interaction.response.send_message(embed=embed)

        return flip_callback
