import discord
from discord import app_commands

from rank.rankcmd import build_mute_toggle_embed, get_rank_store
from slash import BaseSlashCommand


class RankMuteSlashCommand(BaseSlashCommand):
    name = "rank_mute"
    description = "Toggle rank-up notifications for yourself."
    category = "Rank"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        async def rank_mute_callback(interaction: discord.Interaction) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            store = get_rank_store(bot)
            embed = build_mute_toggle_embed(store, interaction.guild.id, interaction.user)
            await interaction.response.send_message(embed=embed, ephemeral=True)

        return rank_mute_callback
