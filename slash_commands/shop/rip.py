import discord
from discord import app_commands

from eco.service import get_eco_ledger
from helper import get_active_prefix
from shop.john_the_ripper import get_rip_cooldown_seconds, handle_rip
from shop.service import get_shop_store
from slash import BaseSlashCommand


class RipSlashCommand(BaseSlashCommand):
    name = "rip"
    description = "Use John the Ripper to steal 5-10% of a member's wallet AC (40% success)."
    category = "Tools"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(user="Member whose wallet you want to rip")
        async def rip_callback(
            interaction: discord.Interaction,
            user: discord.Member,
        ) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return

            shop_store = get_shop_store(bot)
            eco_ledger = get_eco_ledger(bot)
            prefix = get_active_prefix(bot, interaction.guild.id)
            cooldown = get_rip_cooldown_seconds(bot)
            embed = handle_rip(
                shop_store=shop_store,
                eco_ledger=eco_ledger,
                guild_id=interaction.guild.id,
                thief=interaction.user,
                target=user,
                cooldown_seconds=cooldown,
                prefix=prefix,
            )
            await interaction.response.send_message(embed=embed)

        return rip_callback
