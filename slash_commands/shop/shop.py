from typing import Literal, Optional

import discord
from discord import app_commands

from shop.view import ShopView
from slash import BaseSlashCommand


class ShopSlashCommand(BaseSlashCommand):
    name = "shop"
    description = "Browse and buy fonts, backgrounds, and items with interactive buttons."
    category = "Shop"

    def build_command(self) -> app_commands.Command:
        bot = self.bot
        prefix = self.config.get("command_prefix", "!")

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(category="Optional starting category filter")
        async def shop_callback(
            interaction: discord.Interaction,
            category: Optional[Literal["all", "font", "background", "secret"]] = "all",
        ) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            view = ShopView(
                bot=bot,
                guild=interaction.guild,
                user_id=interaction.user.id,
                prefix=prefix,
                category=category or "all",
            )
            await interaction.response.send_message(
                embed=view.build_current_embed(),
                view=view,
            )

        return shop_callback
