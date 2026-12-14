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


@pytest.mark.asyncio
async def test_resolve_timeout_material_tiebreak_and_race_guard(tmp_path, monkeypatch):
    ranks_file = tmp_path / "ranks.json"
    monkeypatch.setattr(ranks, "RANKS_FILE", str(ranks_file))
    bot = FakeBot(str(tmp_path / "chess.db"))
    mgr = s.get_chess_manager(bot)

    g1 = mgr.create_game(1, 2, guild_channel_id=500, time_limit_seconds=300)
    g1.white_id, g1.black_id = 1, 2
    g1.board = s.pychess.Board("4k3/8/8/8/8/8/8/4K2Q w - - 0 1")
    mgr._persist_game(g1)

    resolved = await s.resolve_timeout(bot, g1)
    assert resolved is True
    assert g1.finished is True
    assert "wins on material" in bot.channels[500].sent[-1]["embed"].description
    # Calling again under race guard is a no-op
    assert await s.resolve_timeout(bot, g1) is False

    # Tied material -> Draw
    g2 = mgr.create_game(1, 2, guild_channel_id=500, time_limit_seconds=300)
    g2.white_id, g2.black_id = 1, 2
    g2.board = s.pychess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
    mgr._persist_game(g2)
    assert await s.resolve_timeout(bot, g2) is True
    assert "Draw" in bot.channels[500].sent[-1]["embed"].description


@pytest.mark.asyncio
async def test_dm_game_view_claim_draw_and_row_limits(tmp_path):
    bot = FakeBot(str(tmp_path / "chess.db"))
    mgr = s.get_chess_manager(bot)
    game = mgr.create_game(1, 2)
    game.white_id, game.black_id = 1, 2
    # Force threefold repetition
    for san in ["Nf3", "Nf6", "Ng1", "Ng8", "Nf3", "Nf6", "Ng1", "Ng8"]:
        game.board.push_san(san)
    assert game.board.can_claim_draw()

    view1 = s.DMGameView(bot, game, viewer_id=1)
    labels1 = [getattr(c, "label", getattr(getattr(c, "item", None), "label", "")) for c in view1.children]
    assert "Claim Draw" in labels1

    # Also test >20 queen moves + Claim Draw fits Discord's 25-item / 5-per-row cap
    # Repeat a queen position 3 times so both >20 moves and can_claim_draw() are True
    game.board = s.pychess.Board("4k3/8/8/3Q4/8/8/8/4K3 w - - 0 1")
    for uci in ["d5e5", "e8d8", "e5d5", "d8e8", "d5e5", "e8d8", "e5d5", "d8e8"]:
        game.board.push_uci(uci)
    assert game.board.can_claim_draw()
    view2 = s.DMGameView(bot, game, viewer_id=1, selected_from=s.pychess.D5)
    assert len(view2.children) <= 25
    row_counts = {}
    for child in view2.children:
        r = child.row if child.row is not None else 0
        row_counts[r] = row_counts.get(r, 0) + 1
    assert all(count <= 5 for count in row_counts.values())
    assert set(row_counts.keys()).issubset({0, 1, 2, 3, 4})


@pytest.mark.asyncio
async def test_restore_active_games_and_dynamic_buttons(tmp_path, monkeypatch):
    import time

    monkeypatch.setattr(ranks, "RANKS_FILE", str(tmp_path / "ranks.json"))
    db_path = str(tmp_path / "chess.db")
    bot1 = FakeBot(db_path)
    mgr1 = s.get_chess_manager(bot1)
    expired = mgr1.create_game(1, 2, guild_channel_id=500, time_limit_seconds=60)
    expired.ends_at = time.time() - 10
    mgr1._persist_game(expired)

    # Second game active with future timer
    bot1_b = FakeBot(db_path)
    mgr1_b = s.get_chess_manager(bot1_b)
    future = mgr1_b.create_solo_game(3, difficulty="easy", guild_channel_id=500, time_limit_seconds=300)
    future.ends_at = time.time() + 120
    mgr1_b._persist_game(future)

    # Fresh bot simulates restart
    bot2 = FakeBot(db_path)
    bot2.users[3] = FakeUser(3)
    await s.restore_active_games(bot2)
    mgr2 = s.get_chess_manager(bot2)

    assert mgr2.get_game(1) is None
    assert mgr2.get_game(2) is None
    restored = mgr2.get_game(3)
    assert restored is not None
    assert restored.game_id == future.game_id
    assert restored.timer_task is not None and not restored.timer_task.done()
    mgr2.end_game(restored)

    # DynamicItem round-trip parsing
    piece_btn = s.ChessPieceButton(future.game_id, s.pychess.E2, "♙ e2", row=0)
    m = s.ChessPieceButton.__discord_ui_compiled_template__.match(piece_btn.custom_id)
    assert m is not None
    rebuilt = await s.ChessPieceButton.from_custom_id(None, piece_btn.item, m)
    assert rebuilt.game_id == future.game_id and rebuilt.square == s.pychess.E2


@pytest.mark.asyncio
async def test_pvp_channel_update_posts_board_png_on_every_move(tmp_path, monkeypatch):
    monkeypatch.setattr(ranks, "RANKS_FILE", str(tmp_path / "ranks.json"))
    bot = FakeBot(str(tmp_path / "chess.db"))
    mgr = s.get_chess_manager(bot)
    game = mgr.create_game(1, 2, guild_channel_id=500, time_limit_seconds=600)
    game.white_id, game.black_id = 1, 2

    ok1, _ = await s.process_dm_move(bot, game, 1, "e4")
    assert ok1 is True
    assert len(bot.channels[500].sent) == 1
    msg1 = bot.channels[500].sent[0]
    assert msg1["file"].filename == "board.png"
    assert "<@1>" in msg1["embed"].description and "e4" in msg1["embed"].description
    assert "Time Left:" in msg1["embed"].description

    ok2, _ = await s.process_dm_move(bot, game, 2, "e5")
    assert ok2 is True
    assert len(bot.channels[500].sent) == 2
    msg2 = bot.channels[500].sent[1]
    assert msg2["file"].filename == "board.png"
    assert "<@2>" in msg2["embed"].description and "e5" in msg2["embed"].description


@pytest.mark.asyncio
async def test_closed_dm_and_uncached_channel_resilience(tmp_path, monkeypatch):
    monkeypatch.setattr(ranks, "RANKS_FILE", str(tmp_path / "ranks.json"))
    bot = FakeBot(str(tmp_path / "chess.db"))

    async def fail_send(**kwargs):
        raise discord.HTTPException(types.SimpleNamespace(status=403, reason="Forbidden"), "Cannot send")

    bot.users[1].send = fail_send
    uncached_ch = FakeChannel(600)
    bot.fetch_channel = lambda cid: _async_return(uncached_ch if cid == 600 else bot.channels[cid])

    mgr = s.get_chess_manager(bot)
    game = mgr.create_game(1, 2, guild_channel_id=600)
    game.white_id, game.black_id = 1, 2

    ok, _ = await s.process_dm_move(bot, game, 1, "e4")
    assert ok is True
    assert len(bot.users[2].sent) == 1
    assert len(uncached_ch.sent) == 1


async def _async_return(val):
    return val


@pytest.mark.asyncio
async def test_challenge_view_time_selector_and_accept_starts_timer(tmp_path):
    bot = FakeBot(str(tmp_path / "chess.db"))
    view = s.ChallengeView(bot, challenger_id=1, opponent_id=2, guild_channel_id=500)
    selects = [c for c in view.children if isinstance(c, discord.ui.Select)]
    assert len(selects) == 1
    assert [opt.value for opt in selects[0].options] == ["none", "3m", "5m", "10m", "15m", "30m"]

    edited = []

    class FakeInteraction:
        def __init__(self, uid: int):
            self.user = types.SimpleNamespace(id=uid)
            self.response = self

        async def edit_message(self, **kwargs):
            edited.append(kwargs)

        async def send_message(self, *a, **kw):
            edited.append({"msg": a, **kw})

    selects[0]._values = ["5m"]
    await selects[0].callback(FakeInteraction(1))
    assert view.time_limit_seconds == 300
    assert "5 min" in edited[-1]["embed"].description

    await view.accept.callback(FakeInteraction(2))
    mgr = s.get_chess_manager(bot)
    game = mgr.get_game(1)
    assert game is not None
    assert game.time_limit_seconds == 300
    assert game.ends_at is not None and game.timer_task is not None
    mgr.end_game(game)


def test_reloader_classifies_and_purges_chess_module(tmp_path):
    import sys
    from reloader import FEATURE_PACKAGES, _HotReloadHandler, purge_feature_modules

    assert "chess" in FEATURE_PACKAGES
    fake_engine = types.SimpleNamespace(base_dir=str(tmp_path))
    handler = _HotReloadHandler(fake_engine)
    assert handler._classify_path(str(tmp_path / "chess" / "service.py")) == "modules"

    saved_modules = {
        name: mod
        for name, mod in list(sys.modules.items())
        if any(name == pkg or name.startswith(f"{pkg}.") for pkg in FEATURE_PACKAGES)
    }
    sys.modules["chess.dummy_mod"] = types.ModuleType("chess.dummy_mod")
    try:
        purge_feature_modules()
        assert "chess.dummy_mod" not in sys.modules
    finally:
        sys.modules.update(saved_modules)


def test_parse_solo_and_challenge_args():
    assert s.parse_solo_args(("5m",)) == ("medium", 300)
    assert s.parse_solo_args(("hard", "10m")) == ("hard", 600)
    assert s.parse_solo_args(("easy",)) == ("easy", None)
    with pytest.raises(ValueError):
        s.parse_solo_args(("hard", "notatime"))


@pytest.mark.asyncio
async def test_restore_active_games_preserves_move_stack_and_threefold_repetition(tmp_path):
    db_path = str(tmp_path / "chess.db")
    bot1 = FakeBot(db_path)
    mgr1 = s.get_chess_manager(bot1)
    game = mgr1.create_game(1, 2, guild_channel_id=500)
    game.white_id, game.black_id = 1, 2
    for idx, mv in enumerate(["Nf3", "Nf6", "Ng1", "Ng8", "Nf3", "Nf6", "Ng1", "Ng8"]):
        actor = 1 if idx % 2 == 0 else 2
        ok, err = await s.process_dm_move(bot1, game, actor, mv)
        assert ok is True, err
    assert game.board.can_claim_threefold_repetition() is True

    bot2 = FakeBot(db_path)
    restored_count = await s.restore_active_games(bot2)
    assert restored_count == 1
    restored = s.get_chess_manager(bot2).get_game(1)
    assert restored is not None
    assert len(restored.board.move_stack) == 8
    assert restored.last_move_squares() is not None
    assert restored.board.can_claim_threefold_repetition() is True


@pytest.mark.asyncio
async def test_chess_action_button_defers_and_handles_closed_dm_offer_and_resign(tmp_path, monkeypatch):
    monkeypatch.setattr(ranks, "RANKS_FILE", str(tmp_path / "ranks.json"))
    bot = FakeBot(str(tmp_path / "chess.db"))
    mgr = s.get_chess_manager(bot)
    game = mgr.create_game(1, 2, guild_channel_id=500)
    game.white_id, game.black_id = 1, 2

    # 1. Closed DM on offer_draw must NOT leave draw_offer_by stuck
    async def closed_send(*args, **kwargs):
        raise discord.HTTPException(types.SimpleNamespace(status=403, reason="Forbidden"), "Closed DM")

    bot.users[2].send = closed_send

    class _Inter:
        def __init__(self, uid: int):
            self.client = bot
            self.user = types.SimpleNamespace(id=uid)
            self.calls = []
            self.response = self
            self.followup = self

        async def defer(self, **kwargs):
            self.calls.append(("defer", kwargs))

        async def send_message(self, *args, **kwargs):
            self.calls.append(("send_message", args, kwargs))

        async def send(self, *args, **kwargs):
            self.calls.append(("followup", args, kwargs))

    offer_btn = s.ChessActionButton(game.game_id, "offer_draw", "0", "Offer Draw", discord.ButtonStyle.secondary)
    inter_offer = _Inter(1)
    await offer_btn.callback(inter_offer)
    assert game.draw_offer_by is None
    assert any(c[0] == "defer" for c in inter_offer.calls)
    assert any("dm" in str(c[1]).lower() or "could not" in str(c[1]).lower() for c in inter_offer.calls if c[0] == "followup")

    # 2. claim_draw must defer BEFORE running claim_draw_game (avoid 3s timeout)
    for idx, mv in enumerate(["Nf3", "Nf6", "Ng1", "Ng8", "Nf3", "Nf6", "Ng1", "Ng8"]):
        actor = 1 if idx % 2 == 0 else 2
        ok, _ = await s.process_dm_move(bot, game, actor, mv)
        assert ok is True

    claim_btn = s.ChessActionButton(game.game_id, "claim_draw", "0", "Claim Draw", discord.ButtonStyle.primary)
    inter_claim = _Inter(1)
    await claim_btn.callback(inter_claim)
    assert inter_claim.calls[0][0] == "defer"
    assert game.finished is True

    # 3. resign on already-finished game returns honest message (never optimistic "You resigned.")
    resign_btn = s.ChessActionButton(game.game_id, "resign", "0", "Resign", discord.ButtonStyle.danger)
    inter_resign = _Inter(2)
    await resign_btn.callback(inter_resign)
    msg_resign = str(inter_resign.calls[-1]).lower()
    assert "no longer active" in msg_resign or "already" in msg_resign


@pytest.mark.asyncio
async def test_slash_chess_and_cb_in_dm_set_guild_channel_id_none(tmp_path):
    from slash_commands.chess.cb import ChessBattleSlashCommand
    from slash_commands.chess.chess import ChessSlashGroup

    bot = FakeBot(str(tmp_path / "chess.db"))
    bot.users[2] = FakeUser(2)
    solo_cmd = ChessSlashGroup(bot, logging.getLogger("test"), {}).build_command().get_command("solo")
    cb_cmd = ChessBattleSlashCommand(bot, logging.getLogger("test"), {}).build_command()

    responses = []

    class _SlashInter:
        def __init__(self, uid: int):
            self.user = types.SimpleNamespace(id=uid, bot=False, mention=f"<@{uid}>")
            self.guild_id = None
            self.guild = None
            self.channel_id = 999999
            self.response = self

        async def send_message(self, *args, **kwargs):
            responses.append((args, kwargs))

    await solo_cmd.callback(_SlashInter(1), difficulty="easy", time_limit=None)
    game = s.get_chess_manager(bot).get_game(1)
    assert game is not None and game.guild_channel_id is None
    s.get_chess_manager(bot).end_game(game)

    await cb_cmd.callback(_SlashInter(3), opponent=types.SimpleNamespace(id=2, bot=False, mention="<@2>"), time_limit=None)
    assert responses[-1][1]["view"].guild_channel_id is None
