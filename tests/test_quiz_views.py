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


def test_quiz_views_defer_before_publishing_rest_calls(tmp_path):
    async def run():
        store = QuizStore(str(tmp_path / "quiz.db"))
        bot = SimpleNamespace(
            quiz_store=store,
            engine=SimpleNamespace(config={"command_prefix": "!"}),
        )
        guild = SimpleNamespace(id=1)
        creator = SimpleNamespace(
            id=99,
            display_name="Admin",
            guild_permissions=discord.Permissions(manage_guild=True),
        )

        ack_log = []

        class TrackingResp:
            def __init__(self):
                self.done = False
                self.edits = []

            def is_done(self):
                return self.done

            async def defer(self, *, ephemeral=False, thinking=False):
                self.done = True
                ack_log.append(("defer", ephemeral, thinking))

            async def send_message(self, content=None, *, embed=None, ephemeral=False, view=None):
                self.done = True
                ack_log.append(("send_message", ephemeral, False))

            async def edit_message(self, content=None, *, embed=None, view=None):
                self.done = True
                ack_log.append(("edit_message", False, False))

        class TrackingFollowup:
            def __init__(self):
                self.sent = []

            async def send(self, content=None, *, embed=None, ephemeral=False):
                self.sent.append((embed, ephemeral))

        class TrackingChannel:
            def __init__(self, channel_id, current_resp_holder):
                self.id = channel_id
                self.holder = current_resp_holder
                self.sent = []

            async def send(self, *, embed=None, **kwargs):
                assert self.holder[0].is_done() is True, "Interaction must be acknowledged before channel.send"
                msg = SimpleNamespace(id=400 + len(self.sent), reactions=[])

                async def add_reaction(emoji):
                    msg.reactions.append(emoji)

                msg.add_reaction = add_reaction
                self.sent.append((embed, msg))
                return msg

        current_resp = [TrackingResp()]
        channel = TrackingChannel(10, current_resp)

        # 1) QuizWinnerModeView button publish defers before channel.send + edits original response
        view = QuizWinnerModeView(
            bot=bot,
            guild=guild,
            channel=channel,
            creator=creator,
            question="Pick one?",
            correct_answer="A",
            options=["Yes", "No"],
        )
        orig_edits = []

        async def edit_original_response(*, embed=None, view=None):
            orig_edits.append((embed, view))

        btn_inter = SimpleNamespace(
            user=creator,
            response=current_resp[0],
            edit_original_response=edit_original_response,
            followup=TrackingFollowup(),
        )
        await view.one_winner_btn.callback(btn_inter)
        assert len(channel.sent) == 1
        assert len(orig_edits) == 1

        # 2) QuizCreateModal 0-option submit defers before channel.send + sends followup
        current_resp[0] = TrackingResp()
        followup = TrackingFollowup()
        c_modal = QuizCreateModal(bot=bot, guild=guild, channel=channel, creator=creator)
        c_modal.question_input._value = "Capital?"
        c_modal.options_input._value = ""
        c_modal.answer_input._value = "Paris"
        await c_modal.on_submit(
            SimpleNamespace(user=creator, response=current_resp[0], followup=followup)
        )
        assert len(channel.sent) == 2
        assert len(followup.sent) == 1 and followup.sent[0][1] is True

    asyncio.run(run())
