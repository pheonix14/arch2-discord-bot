from typing import Optional

import discord
from discord import app_commands

from rank.rankcmd import build_user_rank_embed, get_rank_store
from slash import BaseSlashCommand


class RankSlashCommand(BaseSlashCommand):
    name = "rank"
    description = "View your rank or another member's rank."
    category = "Rank"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(member="Optional member to inspect")
        async def rank_callback(
            interaction: discord.Interaction,
            member: Optional[discord.Member] = None,
        ) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            store = get_rank_store(bot)
            target = member or interaction.user
            embed = build_user_rank_embed(store, interaction.guild, target)
            await interaction.response.send_message(embed=embed)

        return rank_callback
