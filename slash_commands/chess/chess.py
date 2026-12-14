from typing import Optional

import discord
from discord import app_commands

from chess.games_filter import is_channel_allowed
from chess.ranks import get_weekly_leaderboard
from chess.service import (
    TIME_LIMIT_PRESETS,
    ChallengeView,
    broadcast_game_state,
    build_challenge_embed,
    format_time_limit,
    get_chess_manager,
    parse_time_limit,
    process_dm_move,
    resign_game,
    send_board_to_player,
    start_match_timer,
)
from helper import build_embed
from slash import BaseSlashCommand

TIME_CHOICES = [app_commands.Choice(name=label, value=val) for label, val in TIME_LIMIT_PRESETS]


class ChessSlashGroup(BaseSlashCommand):
    name = "chess"
    description = "Play real-time chess through DMs."
    category = "Chess"

    def build_command(self) -> app_commands.Group:
        bot = self.bot
        group = app_commands.Group(name=self.name, description=self.description)

        @group.command(name="challenge", description="Challenge another player to a real-time DM chess match.")
        @app_commands.describe(opponent="The player you want to challenge", time_limit="Optional match time limit")
        @app_commands.choices(time_limit=TIME_CHOICES)
        async def challenge_sub(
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

            await interaction.response.defer(ephemeral=True, thinking=True)
            ok = await resign_game(bot, game, interaction.user.id)
            await interaction.followup.send(
                "You resigned the match." if ok else "Game is already over.",
                ephemeral=True,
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
        @app_commands.describe(difficulty="AI difficulty (easy, medium, hard)", time_limit="Optional match time limit")
        @app_commands.choices(
            difficulty=[
                app_commands.Choice(name="Easy", value="easy"),
                app_commands.Choice(name="Medium", value="medium"),
                app_commands.Choice(name="Hard", value="hard"),
            ],
            time_limit=TIME_CHOICES,
        )
        async def solo_sub(
            interaction: discord.Interaction,
            difficulty: str = "medium",
            time_limit: Optional[str] = None,
        ) -> None:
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

            time_limit_seconds = parse_time_limit(time_limit)
            game = manager.create_solo_game(
                interaction.user.id,
                difficulty=difficulty,
                guild_channel_id=interaction.channel_id if interaction.guild_id else None,
                time_limit_seconds=time_limit_seconds,
            )
            start_match_timer(bot, game)
            timer_line = (
                f"\n**Time Limit:** {format_time_limit(time_limit_seconds)} (<t:{int(game.ends_at)}:R>)"
                if game.ends_at is not None
                else ""
            )
            await interaction.response.send_message(
                embed=build_embed(
                    "Solo Chess Started!",
                    f"Playing against **Archy AI ({difficulty.title()})**.{timer_line}\nCheck your DMs to play in real time!",
                )
            )
            await broadcast_game_state(bot, game, status_note=f"Solo match vs Archy AI ({difficulty.title()})! You are White.")

        return group
