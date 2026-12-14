from typing import Optional

import discord
from discord import app_commands

from chess.games_filter import is_channel_allowed
from chess.service import (
    TIME_LIMIT_PRESETS,
    ChallengeView,
    build_challenge_embed,
    get_chess_manager,
    parse_time_limit,
)
from helper import build_embed
from slash import BaseSlashCommand

TIME_CHOICES = [app_commands.Choice(name=label, value=val) for label, val in TIME_LIMIT_PRESETS]


class ChessBattleSlashCommand(BaseSlashCommand):
    name = "cb"
    description = "Shortcut: challenge a player to a real-time DM chess match."
    category = "Chess"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(opponent="The player you want to challenge", time_limit="Optional match time limit")
        @app_commands.choices(time_limit=TIME_CHOICES)
        async def cb_callback(
            interaction: discord.Interaction,
            opponent: discord.Member,
            time_limit: Optional[str] = None,
        ) -> None:
            if not is_channel_allowed(interaction.guild_id, "chess", interaction.channel_id):
                await interaction.response.send_message(
                    embed=build_embed("Channel Restricted", "Chess commands are not enabled in this channel."),
                    ephemeral=True,
                )
                return
            if opponent.bot or opponent.id == interaction.user.id:
                await interaction.response.send_message(
                    embed=build_embed("Chess Challenge", "You must challenge another human player."),
                    ephemeral=True,
                )
                return

            manager = get_chess_manager(bot)
            if manager.get_game(interaction.user.id) or manager.get_game(opponent.id):
                await interaction.response.send_message(
                    embed=build_embed("Chess Challenge", "One of you is already in an active chess match."),
                    ephemeral=True,
                )
                return

            time_limit_seconds = parse_time_limit(time_limit)
            view = ChallengeView(
                bot=bot,
                challenger_id=interaction.user.id,
                opponent_id=opponent.id,
                guild_channel_id=interaction.channel_id if interaction.guild_id else None,
                time_limit_seconds=time_limit_seconds,
            )
            await interaction.response.send_message(
                embed=build_challenge_embed(interaction.user.id, opponent.id, time_limit_seconds),
                view=view,
            )

        return cb_callback
