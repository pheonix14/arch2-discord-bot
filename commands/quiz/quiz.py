from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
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


class QuizCommand(BasePrefixCommand):
    name = "quiz"
    description = "Answer quizzes or create/close quizzes (admin)."
    usage = "quiz create <question> | [optA | optB | ...] | <answer>  OR  quiz answer <guess>"
    category = "Quiz"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        if not args:
            await ctx.reply(embed=build_embed("Usage", f"`{self.usage}`"), mention_author=False)
            return

        sub = str(args[0]).lower()
        quiz_store = get_quiz_store(self.bot)

        if sub == "answer":
            guess = " ".join(str(a) for a in args[1:]).strip()
            if not guess:
                await ctx.reply(embed=build_embed("Usage", "`quiz answer <your answer>`"), mention_author=False)
                return
            eco_ledger = get_eco_ledger(self.bot)
            embed = handle_quiz_guess(
                quiz_store=quiz_store,
                eco_ledger=eco_ledger,
                guild_id=ctx.guild.id,
                channel_id=ctx.channel.id,
                user=ctx.author,
                guess=guess,
                via_message=False,
            )
            if embed is not None:
                if (embed.title or "") == "Reaction-Only Quiz":
                    await ctx.reply(embed=embed, delete_after=10.0, mention_author=False)
                else:
                    await ctx.reply(embed=embed, mention_author=False)
            return

        if sub in ("create", "close", "stop"):
            if not is_rank_admin(ctx.author):
                await ctx.reply(
                    embed=build_embed("Permission Denied", "Manage Server or Administrator permission is required."),
                    mention_author=False,
                )
                return

            if sub in ("close", "stop"):
                closed = quiz_store.close_active_quiz(ctx.channel.id)
                msg = "Closed the active quiz in this channel." if closed else "No active quiz to close."
                await ctx.reply(embed=build_embed("Quiz Status", msg), mention_author=False)
                return

            raw = " ".join(str(a) for a in args[1:]).strip()
            parts = [p.strip() for p in raw.split("|") if p.strip()]
            if len(parts) < 2:
                await ctx.reply(
                    embed=build_embed(
                        "Usage",
                        "`quiz create Question? | CorrectAnswer` or `quiz create Question? | OptA | OptB | CorrectAnswer`",
                    ),
                    mention_author=False,
                )
                return

            question = parts[0]
            correct = parts[-1]
            options = parts[1:-1] if len(parts) > 2 else []
            ok, data, err = validate_quiz_inputs(
                question=question,
                correct_answer=correct,
                options=options,
            )
            if not ok or data is None:
                await ctx.reply(
                    embed=err or build_embed("Invalid Quiz", "Invalid quiz parameters."),
                    mention_author=False,
                )
                return

            if data["options"]:
                mode_view = QuizWinnerModeView(
                    bot=self.bot,
                    guild=ctx.guild,
                    channel=ctx.channel,
                    creator=ctx.author,
                    question=data["question"],
                    correct_answer=data["correct_answer"],
                    options=data["options"],
                )
                prompt_msg = await ctx.reply(
                    embed=build_embed(
                        "Choose Winner Mode",
                        f"**{data['question']}**\nSelect how many winners can claim this reaction quiz:",
                    ),
                    view=mode_view,
                    mention_author=False,
                )
                mode_view.source_message = prompt_msg
                return

            _, embed = create_quiz_and_embed(
                bot=self.bot,
                guild=ctx.guild,
                channel_id=ctx.channel.id,
                creator=ctx.author,
                question=data["question"],
                correct_answer=data["correct_answer"],
                options=[],
            )
            await ctx.reply(embed=embed, mention_author=False)
            return

        await ctx.reply(embed=build_embed("Usage", f"`{self.usage}`"), mention_author=False)
