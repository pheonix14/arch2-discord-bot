import discord
from discord import app_commands

from rank.rankcmd import build_period_embed, get_rank_store
from slash import BaseSlashCommand


class WeeklySlashCommand(BaseSlashCommand):
    name = "weekly"
    description = "Show the weekly XP leaderboard."
    category = "Rank"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        async def weekly_callback(interaction: discord.Interaction) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            store = get_rank_store(bot)
            embed = build_period_embed("week", store, interaction.guild)
            await interaction.response.send_message(embed=embed)

        return weekly_callback
