import discord
from discord import app_commands

from chess.games_filter import is_channel_allowed
from chess.ranks import get_weekly_leaderboard, record_chess_result
from chess.service import (
    ChallengeView,
    broadcast_game_state,
    get_chess_manager,
    process_dm_move,
    send_board_to_player,
)
from helper import build_embed
from slash import BaseSlashCommand


class ChessSlashGroup(BaseSlashCommand):
    name = "chess"
    description = "Play real-time chess through DMs."
    category = "Chess"

    def build_command(self) -> app_commands.Group:
        bot = self.bot
        group = app_commands.Group(name=self.name, description=self.description)

        @group.command(name="challenge", description="Challenge another player to a real-time DM chess match.")
        @app_commands.describe(opponent="The player you want to challenge")
        async def challenge_sub(interaction: discord.Interaction, opponent: discord.Member) -> None:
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

        @group.command(name="move", description="Make a move in your active chess game.")
        @app_commands.describe(move="Move in SAN (e.g. e4, Nf3, O-O) or UCI (e.g. e2e4)")
        async def move_sub(interaction: discord.Interaction, move: str) -> None:
            manager = get_chess_manager(bot)
            game = manager.get_game(interaction.user.id)
            if game is None or game.finished:
                await interaction.response.send_message("You are not in an active chess game.", ephemeral=True)
                return

            await interaction.response.defer(ephemeral=True)
            ok, err = await process_dm_move(bot, game, interaction.user.id, move)
            if ok:
                await interaction.followup.send(f"Played `{move}`.", ephemeral=True)
            else:
                await interaction.followup.send(err or "Invalid move.", ephemeral=True)

        @group.command(name="board", description="Send the current chess board to your DM.")
        async def board_sub(interaction: discord.Interaction) -> None:
            manager = get_chess_manager(bot)
            game = manager.get_game(interaction.user.id)
            if game is None or game.finished:
                await interaction.response.send_message("You are not in an active chess game.", ephemeral=True)
                return

            await interaction.response.defer(ephemeral=True)
            sent = await send_board_to_player(bot, game, interaction.user.id)
            msg = "Sent the current board to your DM." if sent else "Could not DM you. Please enable DMs."
            await interaction.followup.send(msg, ephemeral=True)

        @group.command(name="resign", description="Resign your active chess game.")
        async def resign_sub(interaction: discord.Interaction) -> None:
            manager = get_chess_manager(bot)
            game = manager.get_game(interaction.user.id)
            if game is None or game.finished:
                await interaction.response.send_message("You are not in an active chess game.", ephemeral=True)
                return

            winner_id = game.opponent_id(interaction.user.id)
            manager.end_game(game)
            record_chess_result(game.white_id, game.black_id, winner_id=winner_id)
            await interaction.response.send_message("You resigned the match.", ephemeral=True)
            await broadcast_game_state(
                bot,
                game,
                status_note=f"**<@{interaction.user.id}> resigned. <@{winner_id}> wins!**",
            )

        @group.command(name="rank", description="Show the weekly chess leaderboard.")
        async def rank_sub(interaction: discord.Interaction) -> None:
            wk, entries = get_weekly_leaderboard(limit=10)
            if not entries:
                await interaction.response.send_message(
                    embed=build_embed(f"Weekly Chess Ranks ({wk})", "No chess games recorded this week yet.")
                )
                return
            lines = [
                f"**#{i + 1}** <@{uid}> — **{s['points']} pts** (`{s['wins']}W / {s['draws']}D / {s['losses']}L`)"
                for i, (uid, s) in enumerate(entries)
            ]
            await interaction.response.send_message(
                embed=build_embed(f"Weekly Chess Ranks ({wk})", "\n".join(lines))
            )

        @group.command(name="solo", description="Play real-time chess against the bot AI in your DMs.")
        @app_commands.describe(difficulty="AI difficulty (easy, medium, hard)")
        @app_commands.choices(
            difficulty=[
                app_commands.Choice(name="Easy", value="easy"),
                app_commands.Choice(name="Medium", value="medium"),
                app_commands.Choice(name="Hard", value="hard"),
            ]
        )
        async def solo_sub(interaction: discord.Interaction, difficulty: str = "medium") -> None:
            if not is_channel_allowed(interaction.guild_id, "chess", interaction.channel_id):
                await interaction.response.send_message(
                    embed=build_embed("Channel Restricted", "Chess commands are not enabled in this channel."),
                    ephemeral=True,
                )
                return
            manager = get_chess_manager(bot)
            if manager.get_game(interaction.user.id):
                await interaction.response.send_message(
                    embed=build_embed("Chess", "You are already in an active chess match."),
                    ephemeral=True,
                )
                return

            game = manager.create_solo_game(
                interaction.user.id,
                difficulty=difficulty,
                guild_channel_id=interaction.channel_id,
            )
            await interaction.response.send_message(
                embed=build_embed(
                    "Solo Chess Started!",
                    f"Playing against **Archy AI ({difficulty.title()})**.\nCheck your DMs to play in real time!",
                )
            )
            await broadcast_game_state(bot, game, status_note=f"Solo match vs Archy AI ({difficulty.title()})! You are White.")

        return group
