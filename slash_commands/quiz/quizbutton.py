import discord
from discord import app_commands

from helper import build_embed, get_active_prefix
from quiz.service import get_quiz_store
from quiz.view import QuizButtonPanelView, build_quizbutton_panel_embed
from rank.rankcmd import is_rank_admin
from slash import BaseSlashCommand


class QuizButtonSlashCommand(BaseSlashCommand):
    name = "quizbutton"
    description = "Admin: Open an interactive button panel to create or close quizzes."
    category = "Quiz"
    admin_only = True

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.default_permissions(manage_guild=True)
        async def quizbutton_callback(interaction: discord.Interaction) -> None:
            if interaction.guild is None or interaction.channel_id is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server channel.",
                    ephemeral=True,
                )
                return

            if not is_rank_admin(interaction.user):
                await interaction.response.send_message(
                    embed=build_embed(
                        "Permission Denied",
                        "Manage Server or Administrator permission is required.",
                    ),
                    ephemeral=True,
                )
                return

            target_channel = interaction.channel or bot.get_channel(interaction.channel_id)
            if target_channel is None:
                try:
                    target_channel = await bot.fetch_channel(interaction.channel_id)
                except discord.HTTPException:
                    target_channel = None
            if target_channel is None:
                await interaction.response.send_message(
                    embed=build_embed(
                        "Channel Unavailable",
                        "Could not access this channel to manage quizzes.",
                    ),
                    ephemeral=True,
                )
                return

            prefix = get_active_prefix(bot, interaction.guild.id)
            quiz_store = get_quiz_store(bot)
            view = QuizButtonPanelView(
                bot=bot,
                guild=interaction.guild,
                channel=target_channel,
                creator=interaction.user,
                prefix=prefix,
            )
            embed = build_quizbutton_panel_embed(quiz_store, interaction.channel_id, prefix)
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
            try:
                view.panel_message = await interaction.original_response()
            except (discord.HTTPException, AttributeError):
                pass

        return quizbutton_callback
