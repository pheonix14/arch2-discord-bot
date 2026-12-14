from typing import Optional

import discord
from discord import app_commands

from eco.service import get_eco_ledger
from helper import build_embed
from quiz.service import (
    create_quiz_and_embed,
    get_quiz_store,
    handle_quiz_guess,
    validate_quiz_inputs,
)
from quiz.view import QuizWinnerModeView
from rank.rankcmd import is_rank_admin
from slash import BaseSlashCommand


class QuizSlashGroup(BaseSlashCommand):
    name = "quiz"
    description = "Create and answer quizzes for ArchCoins rewards."
    category = "Quiz"

    def build_command(self) -> app_commands.Group:
        bot = self.bot
        group = app_commands.Group(name=self.name, description=self.description)

        @group.command(name="create", description="Admin: Create a quiz (reward auto-set between 300 and 500).")
        @app_commands.describe(
            question="Quiz question",
            correct_answer="Correct answer text or option letter (A/B/C/D)",
            option_a="Optional choice A",
            option_b="Optional choice B",
            option_c="Optional choice C",
            option_d="Optional choice D",
        )
        async def create_sub(
            interaction: discord.Interaction,
            question: str,
            correct_answer: str,
            option_a: Optional[str] = None,
            option_b: Optional[str] = None,
            option_c: Optional[str] = None,
            option_d: Optional[str] = None,
        ) -> None:
            if interaction.guild is None or interaction.channel_id is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server channel.",
                    ephemeral=True,
                )
                return
            if not is_rank_admin(interaction.user):
                await interaction.response.send_message(
                    embed=build_embed("Permission Denied", "Manage Server or Administrator permission is required."),
                    ephemeral=True,
                )
                return

            options = [opt for opt in (option_a, option_b, option_c, option_d) if opt]
            ok, data, err = validate_quiz_inputs(
                question=question,
                correct_answer=correct_answer,
                options=options,
            )
            if not ok or data is None:
                await interaction.response.send_message(
                    embed=err or build_embed("Invalid Quiz", "Invalid quiz parameters."),
                    ephemeral=True,
                )
                return

            if data["options"]:
                target_channel = interaction.channel or bot.get_channel(interaction.channel_id)
                if target_channel is None:
                    try:
                        target_channel = await bot.fetch_channel(interaction.channel_id)
                    except discord.HTTPException:
                        target_channel = None
                if target_channel is None:
                    await interaction.response.send_message(
                        embed=build_embed("Channel Unavailable", "Could not access this channel to post the quiz."),
                        ephemeral=True,
                    )
                    return
                mode_view = QuizWinnerModeView(
                    bot=bot,
                    guild=interaction.guild,
                    channel=target_channel,
                    creator=interaction.user,
                    question=data["question"],
                    correct_answer=data["correct_answer"],
                    options=data["options"],
                )
                await interaction.response.send_message(
                    embed=build_embed(
                        "Choose Winner Mode",
                        f"**{data['question']}**\nSelect how many winners can claim this reaction quiz:",
                    ),
                    view=mode_view,
                    ephemeral=True,
                )
                return

            ok, embed = create_quiz_and_embed(
                bot=bot,
                guild=interaction.guild,
                channel_id=interaction.channel_id,
                creator=interaction.user,
                question=data["question"],
                correct_answer=data["correct_answer"],
                options=[],
            )
            await interaction.response.send_message(embed=embed, ephemeral=not ok)

        @group.command(name="answer", description="Submit an answer for the active quiz in this channel.")
        @app_commands.describe(guess="Your answer or option letter (A/B/C/D)")
        async def answer_sub(interaction: discord.Interaction, guess: str) -> None:
            if interaction.guild is None or interaction.channel_id is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server channel.",
                    ephemeral=True,
                )
                return
            quiz_store = get_quiz_store(bot)
            eco_ledger = get_eco_ledger(bot)
            embed = handle_quiz_guess(
                quiz_store=quiz_store,
                eco_ledger=eco_ledger,
                guild_id=interaction.guild.id,
                channel_id=interaction.channel_id,
                user=interaction.user,
                guess=guess,
                via_message=False,
            )
            if embed is None:
                return
            is_winner = "Solved" in (embed.title or "")
            await interaction.response.send_message(embed=embed, ephemeral=not is_winner)

        @group.command(name="close", description="Admin: Close the active quiz in this channel.")
        async def close_sub(interaction: discord.Interaction) -> None:
            if interaction.guild is None or interaction.channel_id is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server channel.",
                    ephemeral=True,
                )
                return
            if not is_rank_admin(interaction.user):
                await interaction.response.send_message(
                    embed=build_embed("Permission Denied", "Manage Server or Administrator permission is required."),
                    ephemeral=True,
                )
                return
            closed = get_quiz_store(bot).close_active_quiz(interaction.channel_id)
            msg = "Closed the active quiz in this channel." if closed else "No active quiz to close."
            await interaction.response.send_message(embed=build_embed("Quiz Status", msg))

        return group
