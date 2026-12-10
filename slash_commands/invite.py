import discord
from discord import app_commands

from helper import build_invite_embed
from slash import BaseSlashCommand


class InviteSlashCommand(BaseSlashCommand):
    name = "invite"
    description = "Get the minimal-permission invite link for the bot."
    category = "Core"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        async def invite_callback(interaction: discord.Interaction) -> None:
            embed = build_invite_embed(bot)
            await interaction.response.send_message(embed=embed)

        return invite_callback
