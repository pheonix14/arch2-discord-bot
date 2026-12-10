from typing import Optional

import discord
from discord import app_commands

from helper import (
    HelpView,
    build_admin_help_embed,
    build_help_embed,
    build_help_pages,
    get_active_prefix,
    is_guild_admin,
)
from slash import BaseSlashCommand


class HelpSlashCommand(BaseSlashCommand):
    name = "help"
    description = "List all commands or view details for a specific command."
    category = "Core"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(command="Optional command name to inspect")
        async def help_callback(
            interaction: discord.Interaction,
            command: Optional[str] = None,
        ) -> None:
            guild_id = interaction.guild.id if interaction.guild else None
            prefix = get_active_prefix(bot, guild_id)
            command_manager = getattr(bot, "command_manager", None)
            slash_manager = getattr(bot, "slash_manager", None)
            admin = is_guild_admin(interaction.user)

            if command:
                embed = build_help_embed(
                    bot=bot,
                    prefix=prefix,
                    command_manager=command_manager,
                    slash_manager=slash_manager,
                    query=command,
                    is_admin=admin,
                )
                await interaction.response.send_message(embed=embed)
                return

            pages = build_help_pages(
                bot=bot,
                prefix=prefix,
                command_manager=command_manager,
                slash_manager=slash_manager,
            )
            view = HelpView(pages, user_id=interaction.user.id)
            await interaction.response.send_message(
                embed=view.current_embed(),
                view=view,
            )

            if admin:
                admin_embed = build_admin_help_embed(
                    bot=bot,
                    prefix=prefix,
                    command_manager=command_manager,
                    slash_manager=slash_manager,
                )
                try:
                    await interaction.user.send(embed=admin_embed)
                except discord.HTTPException:
                    await interaction.followup.send(
                        embed=admin_embed,
                        ephemeral=True,
                    )

        return help_callback
