from typing import Optional

import discord
from discord import app_commands

from chess.games_filter import (
    AVAILABLE_GAMES,
    add_channel_filter,
    get_guild_filters,
    remove_channel_filter,
)
from helper import build_embed
from rank.rankcmd import is_rank_admin
from slash import BaseSlashCommand


class GamesSlashGroup(BaseSlashCommand):
    name = "games"
    description = "List games and configure allowed channels for game commands."
    category = "Games"

    def build_command(self) -> app_commands.Group:
        group = app_commands.Group(name=self.name, description=self.description)

        @group.command(name="list", description="List all available games and current channel filters.")
        async def list_sub(interaction: discord.Interaction) -> None:
            games_str = ", ".join(f"`{g}`" for g in AVAILABLE_GAMES)
            lines = [f"**Available games:** {games_str}"]
            if interaction.guild_id:
                filters = get_guild_filters(interaction.guild_id)
                if filters:
                    lines.append("\n**Channel Filters:**")
                    for game_name, ch_ids in filters.items():
                        ch_mentions = ", ".join(f"<#{cid}>" for cid in ch_ids)
                        lines.append(f"- `{game_name}`: {ch_mentions}")
                else:
                    lines.append("\nNo channel filters set (all channels allowed).")
            await interaction.response.send_message(embed=build_embed("Games & Channel Filters", "\n".join(lines)))

        @group.command(name="filter", description="Admin: Allow a game's commands in a specific channel.")
        @app_commands.describe(game="Game name (chess, quiz, all)", channel="Channel to allow")
        @app_commands.choices(
            game=[app_commands.Choice(name=g, value=g) for g in AVAILABLE_GAMES]
        )
        async def filter_sub(
            interaction: discord.Interaction,
            game: str,
            channel: Optional[discord.TextChannel] = None,
        ) -> None:
            if interaction.guild_id is None:
                await interaction.response.send_message("Use this in a server.", ephemeral=True)
                return
            if not is_rank_admin(interaction.user):
                await interaction.response.send_message("Manage Server or Administrator permission required.", ephemeral=True)
                return
            target = channel or interaction.channel
            if target is None:
                await interaction.response.send_message("Could not determine channel.", ephemeral=True)
                return
            add_channel_filter(interaction.guild_id, game, target.id)
            await interaction.response.send_message(
                embed=build_embed("Channel Filter Updated", f"Allowed `{game}` commands in {target.mention}.")
            )

        @group.command(name="unfilter", description="Admin: Remove a channel from a game's filter.")
        @app_commands.describe(game="Game name (chess, quiz, all)", channel="Channel to remove")
        @app_commands.choices(
            game=[app_commands.Choice(name=g, value=g) for g in AVAILABLE_GAMES]
        )
        async def unfilter_sub(
            interaction: discord.Interaction,
            game: str,
            channel: Optional[discord.TextChannel] = None,
        ) -> None:
            if interaction.guild_id is None:
                await interaction.response.send_message("Use this in a server.", ephemeral=True)
                return
            if not is_rank_admin(interaction.user):
                await interaction.response.send_message("Manage Server or Administrator permission required.", ephemeral=True)
                return
            target = channel or interaction.channel
            if target is None:
                await interaction.response.send_message("Could not determine channel.", ephemeral=True)
                return
            removed = remove_channel_filter(interaction.guild_id, game, target.id)
            msg = f"Removed {target.mention} from `{game}` filter." if removed else f"{target.mention} was not in `{game}` filter."
            await interaction.response.send_message(embed=build_embed("Channel Filter Updated", msg))

        return group
