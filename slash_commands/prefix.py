from typing import Optional

import discord
from discord import app_commands

from helper import build_embed, get_active_prefix, get_preference_store
from rank.rankcmd import is_rank_admin
from slash import BaseSlashCommand


class PrefixSlashCommand(BaseSlashCommand):
    name = "prefix"
    description = "View or set a custom command prefix for this server."
    category = "Core"

    def build_command(self) -> app_commands.Command:
        bot = self.bot
        config = self.config

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(new_prefix="New prefix (1-5 chars, no spaces) or 'reset'")
        async def prefix_callback(
            interaction: discord.Interaction,
            new_prefix: Optional[str] = None,
        ) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return

            if not new_prefix:
                current = get_active_prefix(bot, interaction.guild.id)
                await interaction.response.send_message(
                    embed=build_embed(
                        title="Server Prefixes",
                        description=(
                            f"Custom prefix: `{current}`\n"
                            "You can also use `archy <command>` or mention the bot (`@Archy <command>`)."
                        ),
                    )
                )
                return

            if not is_rank_admin(interaction.user):
                await interaction.response.send_message(
                    embed=build_embed("Permission Denied", "Manage Server or Administrator permission is required."),
                    ephemeral=True,
                )
                return

            prefs = get_preference_store(bot)
            clean = new_prefix.strip()
            if clean.lower() == "reset":
                prefs.reset_guild_prefix(interaction.guild.id)
                default_prefix = config.get("command_prefix", "!")
                await interaction.response.send_message(
                    embed=build_embed(
                        "Prefix Reset",
                        f"Server prefix reset to `{default_prefix}`. `archy ` and bot mentions remain active.",
                    )
                )
                return

            try:
                updated = prefs.set_guild_prefix(interaction.guild.id, clean)
            except ValueError as exc:
                await interaction.response.send_message(
                    embed=build_embed("Invalid Prefix", str(exc)),
                    ephemeral=True,
                )
                return

            await interaction.response.send_message(
                embed=build_embed(
                    "Prefix Updated",
                    f"Server prefix set to `{updated}`. `archy ` and bot mentions also remain active.",
                )
            )

        return prefix_callback
