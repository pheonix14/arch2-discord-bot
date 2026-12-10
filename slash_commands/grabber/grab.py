from typing import Optional

import discord
from discord import app_commands

from grabber.dropper import (
    build_balance_embed,
    claim_drop,
    get_grabber_store,
)
from profile.service import ensure_profile
from slash import BaseSlashCommand


class GrabSlashCommand(BaseSlashCommand):
    name = "grab"
    description = "Claim an active money drop with a code or check your balance."
    category = "Grabber"

    def build_command(self) -> app_commands.Command:
        bot = self.bot
        prefix = self.config.get("command_prefix", "!")

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(code="Optional drop code to claim")
        async def grab_callback(
            interaction: discord.Interaction,
            code: Optional[str] = None,
        ) -> None:
            if interaction.guild is None or interaction.channel_id is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server channel.",
                    ephemeral=True,
                )
                return

            store = get_grabber_store(bot)
            ensure_profile(bot, interaction.guild.id, interaction.user)
            if not code:
                embed = build_balance_embed(store, interaction.guild, interaction.user, prefix)
                await interaction.response.send_message(embed=embed)
                return

            success, embed = claim_drop(
                store=store,
                guild_id=interaction.guild.id,
                channel_id=interaction.channel_id,
                user=interaction.user,
                code=code,
            )
            await interaction.response.send_message(embed=embed, ephemeral=not success)

        return grab_callback
