import discord
from discord import app_commands

from eco.ledger import EconomyError
from eco.service import get_eco_ledger, handle_withdraw, parse_amount_token
from helper import build_embed
from slash import BaseSlashCommand


class WithdrawSlashCommand(BaseSlashCommand):
    name = "withdraw"
    description = "Withdraw ArchCoins from your bank to your wallet."
    category = "Economy"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(amount="Amount to withdraw or 'all'")
        async def withdraw_callback(
            interaction: discord.Interaction,
            amount: str,
        ) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            try:
                parsed = parse_amount_token(amount)
            except EconomyError as exc:
                await interaction.response.send_message(
                    embed=build_embed("Invalid Amount", str(exc)),
                    ephemeral=True,
                )
                return
            ledger = get_eco_ledger(bot)
            embed = handle_withdraw(ledger, interaction.guild.id, interaction.user, parsed)
            await interaction.response.send_message(embed=embed)

        return withdraw_callback
