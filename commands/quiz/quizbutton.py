from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from helper import build_embed, get_active_prefix
from quiz.service import get_quiz_store
from quiz.view import QuizButtonPanelView, build_quizbutton_panel_embed
from rank.rankcmd import is_rank_admin


class QuizButtonCommand(BasePrefixCommand):
    name = "quizbutton"
    description = "Open an interactive button panel to create or close quizzes (admin)."
    usage = "quizbutton"
    category = "Quiz"
    admin_only = True

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        if not is_rank_admin(ctx.author):
            await ctx.reply(
                embed=build_embed(
                    "Permission Denied",
                    "Manage Server or Administrator permission is required.",
                ),
                mention_author=False,
            )
            return

        prefix = get_active_prefix(self.bot, ctx.guild.id)
        quiz_store = get_quiz_store(self.bot)
        view = QuizButtonPanelView(
            bot=self.bot,
            guild=ctx.guild,
            channel=ctx.channel,
            creator=ctx.author,
            prefix=prefix,
        )
        embed = build_quizbutton_panel_embed(quiz_store, ctx.channel.id, prefix)
        panel_msg = await ctx.reply(embed=embed, view=view, mention_author=False)
        view.panel_message = panel_msg
