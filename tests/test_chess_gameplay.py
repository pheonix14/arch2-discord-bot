import logging
import types

import discord
import pytest

import chess.ranks as ranks
import chess.service as s
from plugins.chess_plugin import ChessPlugin


class FakeDMMessage:
    def __init__(self, author_id: int, content: str):
        self.author = types.SimpleNamespace(bot=False, id=author_id)
        self.channel = object.__new__(discord.DMChannel)
        self.content = content
        self.guild = None
        self.replies = []

    async def reply(self, text=None, **kwargs):
        self.replies.append((text, kwargs))


class FakeChannel:
    def __init__(self, channel_id: int):
        self.id = channel_id
        self.sent = []

    async def send(self, **kwargs):
        msg = types.SimpleNamespace(id=len(self.sent) + 100, channel=self)
        self.sent.append(kwargs)
        return msg


class FakeUser:
    def __init__(self, uid: int):
        self.id = uid
        self.sent = []
        self.edited = []

    async def send(self, **kwargs):
        msg_id = len(self.sent) + 1000
        user_ref = self

        async def _edit(**edit_kwargs):
            user_ref.edited.append((msg_id, edit_kwargs))

        msg = types.SimpleNamespace(
            id=msg_id,
            channel=types.SimpleNamespace(id=self.id),
            edit=_edit,
        )
        self.sent.append(kwargs)
        return msg


class FakeBot:
    def __init__(self, db_path: str):
        self.user = types.SimpleNamespace(id=999, name="Archy")
        self.engine = types.SimpleNamespace(
            base_dir=".",
            config={"chess_db_path": db_path, "command_prefix": "!"},
            logger=logging.getLogger("test"),
        )
        self.preference_store = None
        self.listeners = {}
        self.users = {1: FakeUser(1), 2: FakeUser(2)}
        self.channels = {500: FakeChannel(500)}
        self.dynamic_items = []

    def add_listener(self, fn, name):
        self.listeners.setdefault(name, []).append(fn)

    def remove_listener(self, fn, name):
        if name in self.listeners and fn in self.listeners[name]:
            self.listeners[name].remove(fn)

    def add_dynamic_items(self, *items):
        self.dynamic_items.extend(items)

    def remove_dynamic_items(self, *items):
        for item in items:
            if item in self.dynamic_items:
                self.dynamic_items.remove(item)

    def get_user(self, uid):
        return self.users.get(uid)

    async def fetch_user(self, uid):
        if uid == 0:
            raise AssertionError("Must never fetch_user(0)")
        return self.users[uid]

    def get_channel(self, cid):
        return self.channels.get(cid)

    async def fetch_channel(self, cid):
        return self.channels[cid]


@pytest.mark.asyncio
async def test_dm_typed_checkmate_via_chess_plugin(tmp_path, monkeypatch):
    monkeypatch.setattr(ranks, "RANKS_FILE", str(tmp_path / "ranks.json"))
    bot = FakeBot(str(tmp_path / "chess.db"))
    plugin = ChessPlugin(logging.getLogger("test"), {})
    plugin.run({"bot": bot})
    on_msg = bot.listeners["on_message"][0]

    mgr = s.get_chess_manager(bot)
    game = mgr.create_game(1, 2, guild_channel_id=500)
    game.white_id, game.black_id = 1, 2
    game.board = s.pychess.Board(
        "rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2"
    )
    mgr._persist_game(game)

    msg = FakeDMMessage(2, "Qh4#")
    await on_msg(msg)

    assert game.finished is True
    assert mgr.get_game(1) is None
    assert mgr.get_game(2) is None
    assert "Checkmate!" in bot.channels[500].sent[-1]["embed"].description


@pytest.mark.asyncio
async def test_dm_typed_resign_via_chess_plugin(tmp_path, monkeypatch):
    monkeypatch.setattr(ranks, "RANKS_FILE", str(tmp_path / "ranks.json"))
    bot = FakeBot(str(tmp_path / "chess.db"))
    plugin = ChessPlugin(logging.getLogger("test"), {})
    plugin.run({"bot": bot})
    on_msg = bot.listeners["on_message"][0]

    mgr = s.get_chess_manager(bot)
    game = mgr.create_game(1, 2, guild_channel_id=500)
    game.white_id, game.black_id = 1, 2

    msg = FakeDMMessage(1, "resign")
    await on_msg(msg)

    assert game.finished is True
    assert mgr.get_game(1) is None
    assert "resigned" in bot.channels[500].sent[-1]["embed"].description.lower()


@pytest.mark.asyncio
async def test_solo_ai_checkmate_never_touches_user_zero(tmp_path, monkeypatch):
    ranks_file = tmp_path / "ranks.json"
    monkeypatch.setattr(ranks, "RANKS_FILE", str(ranks_file))
    bot = FakeBot(str(tmp_path / "chess.db"))
    mgr = s.get_chess_manager(bot)
    game = mgr.create_solo_game(1, difficulty="easy", guild_channel_id=500)
    game.board = s.pychess.Board("7k/5Q2/6K1/8/8/8/8/8 w - - 0 1")

    ok, err = await s.process_dm_move(bot, game, 1, "Qg7#")
    assert ok is True and err is None
    assert game.finished is True
    assert not ranks_file.exists()
    assert "<@0>" not in bot.channels[500].sent[-1]["embed"].description
