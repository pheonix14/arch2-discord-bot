from typing import Optional

import discord
from discord import app_commands

from helper import get_active_prefix
from pogo_link.watcher import get_pogo_store, handle_pogoidset
from slash import BaseSlashCommand


class PogoIdSetSlashCommand(BaseSlashCommand):
    name = "pogoidset"
    description = "Link your Pogo Member ID (e.g. BCL-AOT-0154) to your Discord account."
    category = "Pogo Link"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(
            pogo_id="Your Pogo ID (e.g. BCL-AOT-0154), or omit to view current link",
            pogo_name="Optional registered Pogo name",
            clear="Set True to unlink your Pogo ID",
        )
        async def pogoidset_callback(
            interaction: discord.Interaction,
            pogo_id: Optional[str] = None,
            pogo_name: Optional[str] = None,
            clear: bool = False,
        ) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            store = get_pogo_store(bot)
            prefix = get_active_prefix(bot, interaction.guild.id)
            embed = handle_pogoidset(
                store,
                interaction.guild,
                interaction.user,
                prefix,
                pogo_id,
                pogo_name,
                clear=clear,
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)

        return pogoidset_callback
