import discord
from discord import app_commands

from eco.service import get_eco_ledger
from helper import get_active_prefix
from shop.service import get_shop_store
from shop.wireshark import get_wireshark_cooldown_seconds, handle_wireshark
from slash import BaseSlashCommand


class WiresharkSlashCommand(BaseSlashCommand):
    name = "wireshark"
    description = "Scan up to 10 recently active users with > 0 AC (Wallet + Total)."
    category = "Tools"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        async def wireshark_callback(interaction: discord.Interaction) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return

            shop_store = get_shop_store(bot)
            eco_ledger = get_eco_ledger(bot)
            prefix = get_active_prefix(bot, interaction.guild.id)
            cooldown = get_wireshark_cooldown_seconds(bot)
            embed = handle_wireshark(
                shop_store=shop_store,
                eco_ledger=eco_ledger,
                guild=interaction.guild,
                user=interaction.user,
                cooldown_seconds=cooldown,
                prefix=prefix,
            )
            await interaction.response.send_message(embed=embed)

        return wireshark_callback
