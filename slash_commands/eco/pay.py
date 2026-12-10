import discord
from discord import app_commands

from eco.service import get_eco_ledger, handle_pay
from slash import BaseSlashCommand


class PaySlashCommand(BaseSlashCommand):
    name = "pay"
    description = "Send ArchCoins from your wallet to another member."
    category = "Economy"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(member="Member to receive AC", amount="Positive AC amount")
        async def pay_callback(
            interaction: discord.Interaction,
            member: discord.Member,
            amount: app_commands.Range[int, 1, 1000000000],
        ) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            ledger = get_eco_ledger(bot)
            embed = handle_pay(ledger, interaction.guild.id, interaction.user, member, amount)
            await interaction.response.send_message(embed=embed)

        return pay_callback
