import pytest

from chess.service import calculate_material_score, parse_time_limit, pychess
from chess.store import ChessStore


def test_parse_time_limit_presets_and_validation():
    assert parse_time_limit(None) is None
    assert parse_time_limit("none") is None
    assert parse_time_limit("unlimited") is None
    assert parse_time_limit("0") is None
    assert parse_time_limit("5m") == 300
    assert parse_time_limit("15") == 900
    with pytest.raises(ValueError):
        parse_time_limit("181m")
    with pytest.raises(ValueError):
        parse_time_limit("abc")


def test_calculate_material_score_values():
    board = pychess.Board("4k3/8/8/8/8/8/PPPP4/4K2Q w - - 0 1")
    white_pts, black_pts = calculate_material_score(board)
    assert (white_pts, black_pts) == (13, 0)


def test_chess_store_save_load_and_finish(tmp_path):
    store = ChessStore(str(tmp_path / "chess.db"))
    store.save_game(
        game_id="abc123",
        white_id=101,
        black_id=202,
        fen=pychess.STARTING_FEN,
        moves=["e4"],
        guild_channel_id=555,
        draw_offer_by=None,
        is_ai=False,
        ai_difficulty="medium",
        time_limit_seconds=300,
        started_at=1000.0,
        ends_at=1300.0,
        pending_from={101: 12},
        last_dm_messages={101: (901, 801)},
        finished=False,
    )
    active = store.load_active_games()
    assert len(active) == 1
    assert active[0]["game_id"] == "abc123"
    assert active[0]["moves"] == ["e4"]
    assert active[0]["pending_from"] == {101: 12}
    assert active[0]["last_dm_messages"] == {101: (901, 801)}
    store.mark_finished("abc123")
    assert store.load_active_games() == []
