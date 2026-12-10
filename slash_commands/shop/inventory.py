from typing import Optional

import discord
from discord import app_commands

from shop.service import build_inventory_embed, get_shop_store
from slash import BaseSlashCommand


class InventorySlashCommand(BaseSlashCommand):
    name = "inventory"
    description = "View your owned shop items or another member's inventory."
    category = "Shop"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(member="Optional member to inspect")
        async def inventory_callback(
            interaction: discord.Interaction,
            member: Optional[discord.Member] = None,
        ) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            shop_store = get_shop_store(bot)
            target = member or interaction.user
            await interaction.response.send_message(
                embed=build_inventory_embed(shop_store, interaction.guild, target)
            )

        return inventory_callback
