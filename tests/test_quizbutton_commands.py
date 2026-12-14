import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import discord

from commands.quiz.quizbutton import QuizButtonCommand
from helper import build_admin_help_embed
from quiz.store import QuizStore
from quiz.view import QuizButtonPanelView
from slash_commands.quiz.quizbutton import QuizButtonSlashCommand


def _make_member(user_id: int, is_admin: bool) -> discord.Member:
    member = MagicMock(spec=discord.Member)
    member.id = user_id
    member.display_name = "Admin" if is_admin else "User"
    member.mention = f"<@{user_id}>"
    member.guild_permissions = (
        discord.Permissions(manage_guild=True) if is_admin else discord.Permissions.none()
    )
    return member


def test_quizbutton_prefix_and_slash_require_admin_and_open_panel(tmp_path):
    store = QuizStore(str(tmp_path / "quiz.db"))
    channel = SimpleNamespace(id=10)
    bot = SimpleNamespace(
        quiz_store=store,
        user=SimpleNamespace(name="Archy"),
        engine=SimpleNamespace(config={"command_prefix": "!"}),
        get_channel=lambda cid: channel if cid == 10 else None,
    )
    prefix_cmd = QuizButtonCommand(
        bot=bot, logger=SimpleNamespace(), config={"command_prefix": "!"}
    )
    slash_builder = QuizButtonSlashCommand(
        bot=bot, logger=SimpleNamespace(), config={"command_prefix": "!"}
    )
    slash_cmd = slash_builder.build_command()

    assert prefix_cmd.admin_only is True
    assert slash_builder.admin_only is True
    assert slash_cmd.default_permissions == discord.Permissions(manage_guild=True)

    replies = []

    async def reply(content=None, *, embed=None, view=None, mention_author=False):
        replies.append((embed, view))
        return SimpleNamespace(id=123)

    non_admin_ctx = SimpleNamespace(
        guild=SimpleNamespace(id=1),
        channel=channel,
        author=_make_member(2, False),
        reply=reply,
    )
    asyncio.run(prefix_cmd.execute(non_admin_ctx))
    assert "Permission Denied" in (replies[-1][0].title or "")

    admin_ctx = SimpleNamespace(
        guild=SimpleNamespace(id=1),
        channel=channel,
        author=_make_member(99, True),
        reply=reply,
    )
    asyncio.run(prefix_cmd.execute(admin_ctx))
    assert isinstance(replies[-1][1], QuizButtonPanelView)

    slash_sent = []

    class FakeResp:
        async def send_message(self, content=None, *, embed=None, view=None, ephemeral=False):
            slash_sent.append((embed, view, ephemeral))

    async def orig_resp():
        return SimpleNamespace(id=456)

    inter = SimpleNamespace(
        guild=SimpleNamespace(id=1),
        channel=channel,
        channel_id=10,
        user=_make_member(99, True),
        response=FakeResp(),
        original_response=orig_resp,
    )
    asyncio.run(slash_cmd.callback(inter))
    assert isinstance(slash_sent[-1][1], QuizButtonPanelView)
    assert slash_sent[-1][2] is True

    help_embed = build_admin_help_embed(
        bot,
        "!",
        SimpleNamespace(commands={"quizbutton": prefix_cmd}),
        SimpleNamespace(commands={"quizbutton": slash_builder}),
    )
    assert "quizbutton" in str(help_embed.fields)
