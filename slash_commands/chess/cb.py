import discord
from discord import app_commands

from chess.games_filter import is_channel_allowed
from chess.service import ChallengeView, get_chess_manager
from helper import build_embed
from slash import BaseSlashCommand


class ChessBattleSlashCommand(BaseSlashCommand):
    name = "cb"
    description = "Shortcut: challenge a player to a real-time DM chess match."
    category = "Chess"

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.describe(opponent="The player you want to challenge")
        async def cb_callback(interaction: discord.Interaction, opponent: discord.Member) -> None:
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

            view = ChallengeView(
                bot=bot,
                challenger_id=interaction.user.id,
                opponent_id=opponent.id,
                guild_channel_id=interaction.channel_id,
            )
            await interaction.response.send_message(
                embed=build_embed(
                    "Chess Challenge",
                    f"{opponent.mention}, {interaction.user.mention} challenges you to a real-time DM chess match!",
                ),
                view=view,
            )

        return cb_callback
