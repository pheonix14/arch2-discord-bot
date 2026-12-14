import discord
from discord import app_commands

from eco.service import get_eco_ledger
from helper import get_active_prefix
from shop.john_the_ripper import get_rip_cooldown_seconds
from shop.service import get_shop_store
from shop.wireshark import build_tools_embed, get_wireshark_cooldown_seconds
from slash import BaseSlashCommand


class ToolsSlashCommand(BaseSlashCommand):
    name = "tools"
    description = "List special shop tools (John the Ripper, Wireshark) and their commands."
    category = "Tools"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        async def tools_callback(interaction: discord.Interaction) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return

            prefix = get_active_prefix(bot, interaction.guild.id)
            shop_store = get_shop_store(bot)
            eco_ledger = get_eco_ledger(bot)
            embed = build_tools_embed(
                shop_store=shop_store,
                eco_ledger=eco_ledger,
                guild=interaction.guild,
                user=interaction.user,
                prefix=prefix,
                rip_cooldown=get_rip_cooldown_seconds(bot),
                wireshark_cooldown=get_wireshark_cooldown_seconds(bot),
            )
            await interaction.response.send_message(embed=embed)

        return tools_callback
