from typing import Any, Awaitable, Callable, Dict, List, Optional

import discord
from discord.ext import commands

from helper import build_embed
from quiz.service import (
    format_winner_rule,
    get_quiz_store,
    publish_quiz_to_channel,
    validate_quiz_inputs,
)
from quiz.store import QuizStore
from rank.rankcmd import is_rank_admin


class WinnerCountModal(discord.ui.Modal, title="Specific Winner Count"):
    """Modal prompting an admin for a positive integer winner limit."""

    count_input = discord.ui.TextInput(
        label="Number of winners",
        placeholder="Enter a whole number (e.g. 3)",
        min_length=1,
        max_length=6,
    )

    def __init__(
        self,
        on_count: Callable[[discord.Interaction, int], Awaitable[None]],
    ) -> None:
        super().__init__(timeout=120.0)
        self.on_count = on_count

    async def on_submit(self, interaction: discord.Interaction) -> None:
        raw = self.count_input.value.strip()
        if not raw.isdigit() or int(raw) < 1:
            await interaction.response.send_message(
                embed=build_embed(
                    "Invalid Winner Count",
                    "Provide a whole number of at least 1.",
                ),
                ephemeral=True,
            )
            return
        await self.on_count(interaction, int(raw))


class QuizWinnerModeView(discord.ui.View):
    """Interactive winner-mode picker shown to an admin before posting an MCQ quiz."""

    def __init__(
        self,
        bot: commands.Bot,
        guild: discord.Guild,
        channel: discord.abc.Messageable,
        creator: discord.abc.User,
        question: str,
        correct_answer: str,
        options: List[str],
        source_message: Optional[discord.Message] = None,
        on_published: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
    ) -> None:
        super().__init__(timeout=120.0)
        self.bot = bot
        self.guild = guild
        self.channel = channel
        self.creator = creator
        self.question = question
        self.correct_answer = correct_answer
        self.options = options
        self.source_message = source_message
        self.on_published = on_published
        self._prompt_message: Optional[discord.Message] = None
        self._published = False

    def _disable_all(self) -> None:
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.creator.id:
            await interaction.response.send_message(
                embed=build_embed(
                    "Not Your Prompt",
                    "Only the admin who started this quiz can choose its winner mode.",
                ),
                ephemeral=True,
            )
            return False
        return True

    async def on_timeout(self) -> None:
        if self._published:
            return
        self._disable_all()
        if self.source_message is not None:
            try:
                await self.source_message.edit(
                    embed=build_embed("Quiz Setup Expired", "Run quiz create again to post."),
                    view=self,
                )
            except discord.HTTPException:
                pass

    async def _publish_and_respond(
        self,
        interaction: discord.Interaction,
        max_winners: Optional[int],
        from_modal: bool = False,
    ) -> None:
        self._published = True
        self._disable_all()
        self.stop()

        if not interaction.response.is_done():
            if from_modal:
                await interaction.response.defer(ephemeral=True, thinking=True)
            else:
                await interaction.response.defer()

        ok, quiz, _msg, err_embed = await publish_quiz_to_channel(
            bot=self.bot,
            guild=self.guild,
            channel=self.channel,
            creator=self.creator,
            question=self.question,
            correct_answer=self.correct_answer,
            options=self.options,
            max_winners=max_winners,
        )
        if ok and quiz is not None:
            status_embed = build_embed(
                "Quiz Posted",
                f"Posted **Quiz #{quiz['quiz_id']}** ({format_winner_rule(max_winners)}) in <#{self.channel.id}>.",
            )
            if self.on_published is not None:
                await self.on_published(quiz)
        else:
            status_embed = err_embed

        if self.source_message is not None:
            if from_modal:
                await interaction.followup.send(embed=status_embed, ephemeral=True)
            try:
                if ok:
                    await self.source_message.delete()
                else:
                    await self.source_message.edit(embed=status_embed, view=None)
            except discord.HTTPException:
                pass
            return

        if from_modal:
            await interaction.followup.send(embed=status_embed, ephemeral=True)
            if self._prompt_message is not None:
                try:
                    await self._prompt_message.edit(embed=status_embed, view=None)
                except discord.HTTPException:
                    pass
            return

        await interaction.edit_original_response(embed=status_embed, view=None)

    @discord.ui.button(label="1 Winner", style=discord.ButtonStyle.primary)
    async def one_winner_btn(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        await self._publish_and_respond(interaction, max_winners=1)

    @discord.ui.button(label="Multiple (Unlimited)", style=discord.ButtonStyle.success)
    async def multiple_btn(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        await self._publish_and_respond(interaction, max_winners=None)

    @discord.ui.button(label="Specific Count", style=discord.ButtonStyle.secondary)
    async def count_btn(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        self._prompt_message = interaction.message

        async def _handle_count(modal_interaction: discord.Interaction, count: int) -> None:
            await self._publish_and_respond(modal_interaction, max_winners=count, from_modal=True)

        await interaction.response.send_modal(WinnerCountModal(_handle_count))


class QuizCreateModal(discord.ui.Modal, title="Create Quiz"):
    """3-field modal for admins to create a quiz without pipe separators."""

    question_input = discord.ui.TextInput(
        label="Question",
        placeholder="What is the capital of France?",
        max_length=300,
    )
    options_input = discord.ui.TextInput(
        label="Options (2-4, one per line; blank=typing)",
        style=discord.TextStyle.paragraph,
        required=False,
        placeholder="Paris\nRome\nMadrid\nBerlin",
        max_length=600,
    )
    answer_input = discord.ui.TextInput(
        label="Correct Answer (A/B/C/D or exact text)",
        placeholder="A or Paris",
        max_length=200,
    )

    def __init__(
        self,
        bot: commands.Bot,
        guild: discord.Guild,
        channel: discord.abc.Messageable,
        creator: discord.abc.User,
        on_published: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
    ) -> None:
        super().__init__(timeout=180.0)
        self.bot = bot
        self.guild = guild
        self.channel = channel
        self.creator = creator
        self.on_published = on_published

    async def on_submit(self, interaction: discord.Interaction) -> None:
        raw_lines = [line.strip() for line in self.options_input.value.splitlines() if line.strip()]
        ok, data, err = validate_quiz_inputs(
            question=self.question_input.value,
            correct_answer=self.answer_input.value,
            options=raw_lines,
        )
        if not ok or data is None:
            await interaction.response.send_message(
                embed=err or build_embed("Invalid Quiz", "Invalid quiz parameters."),
                ephemeral=True,
            )
            return

        if data["options"]:
            mode_view = QuizWinnerModeView(
                bot=self.bot,
                guild=self.guild,
                channel=self.channel,
                creator=self.creator,
                question=data["question"],
                correct_answer=data["correct_answer"],
                options=data["options"],
                on_published=self.on_published,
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

        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True, thinking=True)

        pub_ok, quiz, _msg, err_embed = await publish_quiz_to_channel(
            bot=self.bot,
            guild=self.guild,
            channel=self.channel,
            creator=self.creator,
            question=data["question"],
            correct_answer=data["correct_answer"],
            options=[],
            max_winners=1,
        )
        if pub_ok and quiz is not None:
            if self.on_published is not None:
                await self.on_published(quiz)
            await interaction.followup.send(
                embed=build_embed(
                    "Quiz Posted",
                    f"Posted typing **Quiz #{quiz['quiz_id']}** in <#{self.channel.id}>.",
                ),
                ephemeral=True,
            )
            return

        await interaction.followup.send(embed=err_embed, ephemeral=True)


def build_quizbutton_panel_embed(
    quiz_store: QuizStore,
    channel_id: int,
    prefix: str,
) -> discord.Embed:
    """Build the admin quiz control-panel status embed for a channel."""
    active = quiz_store.get_active_quiz(channel_id)
    if active is None:
        return build_embed(
            title="Quiz Control Panel",
            description=(
                "No active quiz in this channel.\n"
                "Use **Create Quiz** below to launch a reaction or typing quiz."
            ),
            footer=f"Prefix: {prefix}quizbutton",
        )

    mode_label = "Reaction-only (🇦–🇩)" if active.get("reaction_only") else "Typing"
    winners_label = format_winner_rule(active.get("max_winners"), int(active.get("winner_count", 0)))
    return build_embed(
        title=f"Quiz Control Panel — Active Quiz #{active['quiz_id']}",
        description=f"**{active['question']}**",
        fields=[
            ("Mode", mode_label, True),
            ("Winners", winners_label, True),
            ("Reward", f"{active['reward_amount']} AC", True),
        ],
        footer=f"Prefix: {prefix}quizbutton",
    )


class QuizButtonPanelView(discord.ui.View):
    """Interactive admin button panel for creating and closing channel quizzes."""

    def __init__(
        self,
        bot: commands.Bot,
        guild: discord.Guild,
        channel: discord.abc.Messageable,
        creator: discord.abc.User,
        prefix: str,
    ) -> None:
        super().__init__(timeout=180.0)
        self.bot = bot
        self.guild = guild
        self.channel = channel
        self.creator = creator
        self.prefix = prefix
        self.panel_message: Optional[discord.Message] = None
        self._sync_button_states()

    def _sync_button_states(self) -> None:
        store = get_quiz_store(self.bot)
        active = store.get_active_quiz(int(getattr(self.channel, "id")))
        self.close_btn.disabled = active is None

    async def _refresh_panel(self) -> None:
        self._sync_button_states()
        if self.panel_message is None:
            return
        embed = build_quizbutton_panel_embed(
            get_quiz_store(self.bot),
            int(getattr(self.channel, "id")),
            self.prefix,
        )
        try:
            await self.panel_message.edit(embed=embed, view=self)
        except discord.HTTPException:
            pass

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.creator.id or not is_rank_admin(interaction.user):
            await interaction.response.send_message(
                embed=build_embed(
                    "Permission Denied",
                    "Only the invoking server admin can use this quiz panel.",
                ),
                ephemeral=True,
            )
            return False
        return True

    async def on_timeout(self) -> None:
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True
        if self.panel_message is not None:
            try:
                await self.panel_message.edit(view=self)
            except discord.HTTPException:
                pass

    @discord.ui.button(label="Create Quiz", style=discord.ButtonStyle.primary)
    async def create_btn(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        if self.panel_message is None and interaction.message is not None:
            self.panel_message = interaction.message

        async def _on_published(_quiz: Dict[str, Any]) -> None:
            await self._refresh_panel()

        await interaction.response.send_modal(
            QuizCreateModal(
                bot=self.bot,
                guild=self.guild,
                channel=self.channel,
                creator=self.creator,
                on_published=_on_published,
            )
        )

    @discord.ui.button(label="Close Active Quiz", style=discord.ButtonStyle.danger)
    async def close_btn(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        store = get_quiz_store(self.bot)
        store.close_active_quiz(int(getattr(self.channel, "id")))
        self._sync_button_states()
        embed = build_quizbutton_panel_embed(
            store,
            int(getattr(self.channel, "id")),
            self.prefix,
        )
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="Refresh", style=discord.ButtonStyle.secondary)
    async def refresh_btn(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        self._sync_button_states()
        embed = build_quizbutton_panel_embed(
            get_quiz_store(self.bot),
            int(getattr(self.channel, "id")),
            self.prefix,
        )
        await interaction.response.edit_message(embed=embed, view=self)
