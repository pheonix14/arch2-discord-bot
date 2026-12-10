import discord
from discord import app_commands

from helper import build_ping_embed
from slash import BaseSlashCommand


class PingSlashCommand(BaseSlashCommand):
    name = "ping"
    description = "Check gateway latency and bot uptime."
    category = "Utility"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        async def ping_callback(interaction: discord.Interaction) -> None:
            start_time = getattr(bot, "start_time", 0.0)
            embed = build_ping_embed(bot, start_time)
            await interaction.response.send_message(embed=embed)

        return ping_callback
