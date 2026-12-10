import discord
from discord import app_commands

from eco.service import get_eco_ledger
from shop.service import get_shop_store, handle_buy
from slash import BaseSlashCommand


class BuySlashCommand(BaseSlashCommand):
    name = "buy"
    description = "Purchase an item from the shop."
    category = "Shop"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(item="Item ID or name (e.g. secret_1)", quantity="Quantity to buy")
        async def buy_callback(
            interaction: discord.Interaction,
            item: str,
            quantity: app_commands.Range[int, 1, 100] = 1,
        ) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            shop_store = get_shop_store(bot)
            eco_ledger = get_eco_ledger(bot)
            embed = handle_buy(
                shop_store,
                eco_ledger,
                interaction.guild.id,
                interaction.user,
                item,
                quantity,
            )
            await interaction.response.send_message(embed=embed)

        return buy_callback
