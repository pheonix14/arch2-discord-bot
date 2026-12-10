from typing import Optional

import discord
from discord import app_commands

from eco.service import build_balance_embed, get_eco_ledger
from slash import BaseSlashCommand


class BalanceSlashCommand(BaseSlashCommand):
    name = "balance"
    description = "Check your wallet, bank, and total ArchCoins (AC)."
    category = "Economy"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(member="Optional member to inspect")
        async def balance_callback(
            interaction: discord.Interaction,
            member: Optional[discord.Member] = None,
        ) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            ledger = get_eco_ledger(bot)
            target = member or interaction.user
            await interaction.response.send_message(
                embed=build_balance_embed(ledger, interaction.guild, target)
            )

        return balance_callback
