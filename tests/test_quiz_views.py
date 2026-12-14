import asyncio
from types import SimpleNamespace

import discord

from quiz.store import QuizStore
from quiz.view import (
    QuizButtonPanelView,
    QuizCreateModal,
    QuizWinnerModeView,
    WinnerCountModal,
    build_quizbutton_panel_embed,
)


def test_build_quizbutton_panel_embed_shows_active_and_empty_states(tmp_path):
    store = QuizStore(str(tmp_path / "quiz.db"))
    empty = build_quizbutton_panel_embed(store, 10, "!")
    assert "no active quiz" in (empty.description or "").lower()

    store.create_quiz(
        1, 10, 99, "Capital?", ["Paris", "Rome"], "Paris", 400, reaction_only=True, max_winners=3
    )
    active = build_quizbutton_panel_embed(store, 10, "!")
    assert "Capital?" in (active.description or "")
    assert "First 3 Winners" in str(active.fields) or "0 / 3" in str(active.fields)


def test_quiz_views_enforce_admin_check_and_winner_count_validation(tmp_path):
    async def run():
        store = QuizStore(str(tmp_path / "quiz.db"))
        bot = SimpleNamespace(
            quiz_store=store,
            engine=SimpleNamespace(config={"command_prefix": "!"}),
        )
        guild = SimpleNamespace(id=1)

        class FakeChannel:
            def __init__(self, channel_id):
                self.id = channel_id
                self.sent = []

            async def send(self, *, embed=None, **kwargs):
                msg = SimpleNamespace(id=300 + len(self.sent), reactions=[])

                async def add_reaction(emoji):
                    msg.reactions.append(emoji)

                msg.add_reaction = add_reaction
                self.sent.append((embed, msg))
                return msg

        channel = FakeChannel(10)
        creator = SimpleNamespace(
            id=99,
            display_name="Admin",
            guild_permissions=discord.Permissions(manage_guild=True),
        )
        other_user = SimpleNamespace(
            id=55,
            guild_permissions=discord.Permissions(manage_guild=True),
        )

        view = QuizWinnerModeView(
            bot=bot,
            guild=guild,
            channel=channel,
            creator=creator,
            question="Q?",
            correct_answer="A",
            options=["Opt1", "Opt2"],
        )
        replies = []

        class FakeResp:
            async def send_message(self, content=None, *, embed=None, ephemeral=False, view=None):
                replies.append((content, embed, ephemeral, view))

            async def edit_message(self, content=None, *, embed=None, view=None):
                replies.append((content, embed, False, view))

        bad_inter = SimpleNamespace(user=other_user, response=FakeResp())
        assert await view.interaction_check(bad_inter) is False
        assert replies[-1][2] is True

        modal = WinnerCountModal(on_count=lambda inter, n: asyncio.sleep(0))
        modal.count_input._value = "0"
        await modal.on_submit(SimpleNamespace(user=creator, response=FakeResp()))
        assert replies[-1][2] is True
        assert "at least 1" in (replies[-1][1].description or "").lower()

        c_modal = QuizCreateModal(bot=bot, guild=guild, channel=channel, creator=creator)
        assert len(c_modal.children) <= 5
        c_modal.question_input._value = "One option?"
        c_modal.options_input._value = "Only one"
        c_modal.answer_input._value = "Only one"
        await c_modal.on_submit(SimpleNamespace(user=creator, response=FakeResp()))
        assert replies[-1][2] is True
        assert "at least 2" in (replies[-1][1].description or "").lower()

        # Valid 2-option modal submission prompts QuizWinnerModeView
        c_modal.question_input._value = "2+2?"
        c_modal.options_input._value = "3\n4"
        c_modal.answer_input._value = "B"
        await c_modal.on_submit(SimpleNamespace(user=creator, response=FakeResp()))
        assert replies[-1][2] is True
        assert isinstance(replies[-1][3], QuizWinnerModeView)

        panel = QuizButtonPanelView(
            bot=bot, guild=guild, channel=channel, creator=creator, prefix="!"
        )
        assert panel.close_btn.disabled is True

    asyncio.run(run())
