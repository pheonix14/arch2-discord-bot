import json
import os
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple


class ChessStore:
    """SQLite-backed store for active and completed chess games."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS chess_games (
                    game_id TEXT PRIMARY KEY,
                    white_id INTEGER NOT NULL,
                    black_id INTEGER NOT NULL,
                    fen TEXT NOT NULL,
                    moves_json TEXT NOT NULL DEFAULT '[]',
                    guild_channel_id INTEGER,
                    draw_offer_by INTEGER,
                    is_ai INTEGER NOT NULL DEFAULT 0,
                    ai_difficulty TEXT NOT NULL DEFAULT 'medium',
                    time_limit_seconds INTEGER,
                    started_at REAL,
                    ends_at REAL,
                    pending_from_json TEXT NOT NULL DEFAULT '{}',
                    last_dm_messages_json TEXT NOT NULL DEFAULT '{}',
                    finished INTEGER NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL
                );
                """
            )

    def save_game(
        self,
        *,
        game_id: str,
        white_id: int,
        black_id: int,
        fen: str,
        moves: List[str],
        guild_channel_id: Optional[int],
        draw_offer_by: Optional[int],
        is_ai: bool,
        ai_difficulty: str,
        time_limit_seconds: Optional[int],
        started_at: Optional[float],
        ends_at: Optional[float],
        pending_from: Dict[int, int],
        last_dm_messages: Dict[int, Tuple[int, int]],
        finished: bool,
    ) -> None:
        pending_payload = {str(k): int(v) for k, v in pending_from.items()}
        dm_payload = {str(k): [int(v[0]), int(v[1])] for k, v in last_dm_messages.items()}
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO chess_games (
                    game_id, white_id, black_id, fen, moves_json, guild_channel_id,
                    draw_offer_by, is_ai, ai_difficulty, time_limit_seconds, started_at,
                    ends_at, pending_from_json, last_dm_messages_json, finished, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(game_id) DO UPDATE SET
                    white_id = excluded.white_id,
                    black_id = excluded.black_id,
                    fen = excluded.fen,
                    moves_json = excluded.moves_json,
                    guild_channel_id = excluded.guild_channel_id,
                    draw_offer_by = excluded.draw_offer_by,
                    is_ai = excluded.is_ai,
                    ai_difficulty = excluded.ai_difficulty,
                    time_limit_seconds = excluded.time_limit_seconds,
                    started_at = excluded.started_at,
                    ends_at = excluded.ends_at,
                    pending_from_json = excluded.pending_from_json,
                    last_dm_messages_json = excluded.last_dm_messages_json,
                    finished = excluded.finished,
                    updated_at = excluded.updated_at
                """,
                (
                    game_id,
                    int(white_id),
                    int(black_id),
                    fen,
                    json.dumps(moves),
                    int(guild_channel_id) if guild_channel_id is not None else None,
                    int(draw_offer_by) if draw_offer_by is not None else None,
                    1 if is_ai else 0,
                    ai_difficulty,
                    int(time_limit_seconds) if time_limit_seconds is not None else None,
                    float(started_at) if started_at is not None else None,
                    float(ends_at) if ends_at is not None else None,
                    json.dumps(pending_payload),
                    json.dumps(dm_payload),
                    1 if finished else 0,
                    time.time(),
                ),
            )

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
        raw_pending = json.loads(row["pending_from_json"] or "{}")
        pending_from = {int(k): int(v) for k, v in raw_pending.items()}
        raw_dm = json.loads(row["last_dm_messages_json"] or "{}")
        last_dm_messages = {
            int(k): (int(v[0]), int(v[1]))
            for k, v in raw_dm.items()
            if isinstance(v, (list, tuple)) and len(v) == 2
        }
        return {
            "game_id": row["game_id"],
            "white_id": int(row["white_id"]),
            "black_id": int(row["black_id"]),
            "fen": row["fen"],
            "moves": list(json.loads(row["moves_json"] or "[]")),
            "guild_channel_id": int(row["guild_channel_id"])
            if row["guild_channel_id"] is not None
            else None,
            "draw_offer_by": int(row["draw_offer_by"])
            if row["draw_offer_by"] is not None
            else None,
            "is_ai": bool(row["is_ai"]),
            "ai_difficulty": row["ai_difficulty"],
            "time_limit_seconds": int(row["time_limit_seconds"])
            if row["time_limit_seconds"] is not None
            else None,
            "started_at": float(row["started_at"]) if row["started_at"] is not None else None,
            "ends_at": float(row["ends_at"]) if row["ends_at"] is not None else None,
            "pending_from": pending_from,
            "last_dm_messages": last_dm_messages,
            "finished": bool(row["finished"]),
            "updated_at": float(row["updated_at"]),
        }

    def load_active_games(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM chess_games WHERE finished = 0 ORDER BY updated_at ASC"
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_game_row(self, game_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM chess_games WHERE game_id = ?",
                (game_id,),
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def mark_finished(self, game_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE chess_games SET finished = 1, updated_at = ? WHERE game_id = ?",
                (time.time(), game_id),
            )
