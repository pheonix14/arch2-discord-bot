import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import discord

from commands.quiz.quiz import QuizCommand
from quiz.store import QuizStore
from quiz.view import QuizWinnerModeView
from slash_commands.quiz.quiz import QuizSlashGroup


def _make_admin_member(user_id: int = 99) -> discord.Member:
    member = MagicMock(spec=discord.Member)
    member.id = user_id
    member.display_name = "Admin"
    member.mention = f"<@{user_id}>"
    member.guild_permissions = discord.Permissions(manage_guild=True)
    return member


def test_prefix_quiz_create_with_options_shows_winner_mode_view_and_answer_blocks_reaction_only(
    tmp_path,
):
    store = QuizStore(str(tmp_path / "quiz.db"))
    bot = SimpleNamespace(
        quiz_store=store,
        engine=SimpleNamespace(config={"command_prefix": "!"}),
    )
    cmd = QuizCommand(
        bot=bot,
        logger=SimpleNamespace(info=lambda *a: None),
        config={"command_prefix": "!"},
    )

    replies = []

    class FakeMsg:
        pass

    async def reply(
        content=None, *, embed=None, view=None, delete_after=None, mention_author=False
    ):
        replies.append((embed, view, delete_after))
        return FakeMsg()

    ctx = SimpleNamespace(
        guild=SimpleNamespace(id=1),
        channel=SimpleNamespace(id=10),
        author=_make_admin_member(99),
        reply=reply,
    )
    asyncio.run(cmd.execute(ctx, "create", "2+2?", "|", "3", "|", "4", "|", "B"))
    assert len(replies) == 1
    assert isinstance(replies[0][1], QuizWinnerModeView)
    assert store.get_active_quiz(10) is None

    q = store.create_quiz(
        1, 10, 99, "2+2?", ["3", "4"], "4", 400, reaction_only=True, max_winners=1
    )
    store.set_quiz_message_id(q["quiz_id"], 901)
    asyncio.run(cmd.execute(ctx, "answer", "B"))
    assert "reaction-only" in (replies[-1][0].description or "").lower()
    assert replies[-1][2] == 10.0


def test_slash_quiz_create_with_options_sends_ephemeral_winner_mode_view_and_blocks_answer(
    tmp_path,
):
    store = QuizStore(str(tmp_path / "quiz.db"))
    channel = SimpleNamespace(id=10)
    bot = SimpleNamespace(
        quiz_store=store,
        engine=SimpleNamespace(config={"command_prefix": "!"}),
        get_channel=lambda cid: channel if cid == 10 else None,
    )
    group = QuizSlashGroup(
        bot=bot,
        logger=SimpleNamespace(info=lambda *a: None),
        config={"command_prefix": "!"},
    ).build_command()
    create_sub = group.get_command("create")
    answer_sub = group.get_command("answer")
    assert create_sub is not None and answer_sub is not None

    sent = []

    class FakeResp:
        async def send_message(self, content=None, *, embed=None, view=None, ephemeral=False):
            sent.append((embed, view, ephemeral))

    inter = SimpleNamespace(
        guild=SimpleNamespace(id=1),
        channel=channel,
        channel_id=10,
        user=_make_admin_member(99),
        response=FakeResp(),
    )
    asyncio.run(
        create_sub.callback(
            inter, question="Sky?", correct_answer="A", option_a="Blue", option_b="Red"
        )
    )
    assert len(sent) == 1
    assert isinstance(sent[0][1], QuizWinnerModeView)
    assert sent[0][2] is True

    q = store.create_quiz(
        1, 10, 99, "Sky?", ["Blue", "Red"], "Blue", 400, reaction_only=True, max_winners=1
    )
    store.set_quiz_message_id(q["quiz_id"], 902)
    asyncio.run(answer_sub.callback(inter, guess="A"))
    assert "reaction-only" in (sent[-1][0].description or "").lower()
    assert sent[-1][2] is True
