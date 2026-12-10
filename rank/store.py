import json
import os
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple


def xp_for_level(level: int) -> int:
    """Return total cumulative XP required to reach a given level."""
    if level <= 0:
        return 0
    return 50 * level * (level + 1)


def level_from_xp(xp: int) -> int:
    """Compute level from total XP."""
    level = 0
    while xp >= xp_for_level(level + 1):
        level += 1
    return level


class RankStore:
    """SQLite-backed storage for XP, period leaderboards, and guild rank settings."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._cooldowns: Dict[Tuple[int, int], float] = {}
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS guild_settings (
                    guild_id INTEGER PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 0,
                    channels TEXT NOT NULL DEFAULT '[]'
                );

                CREATE TABLE IF NOT EXISTS user_settings (
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    muted INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id)
                );

                CREATE TABLE IF NOT EXISTS xp_totals (
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    period_type TEXT NOT NULL,
                    period_key TEXT NOT NULL,
                    xp INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id, period_type, period_key)
                );

                CREATE TABLE IF NOT EXISTS rank_cooldowns (
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    last_award_at REAL NOT NULL DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id)
                );
                """
            )

    def get_guild_settings(self, guild_id: int) -> Dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT enabled, channels FROM guild_settings WHERE guild_id = ?",
                (guild_id,),
            ).fetchone()
        if not row:
            return {"enabled": False, "channels": []}
        try:
            channels = json.loads(row["channels"])
        except Exception:
            channels = []
        return {"enabled": bool(row["enabled"]), "channels": [int(c) for c in channels]}

    def set_guild_enabled(self, guild_id: int, enabled: bool) -> None:
        current = self.get_guild_settings(guild_id)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO guild_settings (guild_id, enabled, channels)
                VALUES (?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET enabled = excluded.enabled
                """,
                (guild_id, 1 if enabled else 0, json.dumps(current["channels"])),
            )

    def set_guild_channels(self, guild_id: int, channel_ids: List[int]) -> None:
        current = self.get_guild_settings(guild_id)
        unique_ids = sorted(set(int(cid) for cid in channel_ids))
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO guild_settings (guild_id, enabled, channels)
                VALUES (?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET channels = excluded.channels
                """,
                (guild_id, 1 if current["enabled"] else 0, json.dumps(unique_ids)),
            )

    def is_user_muted(self, guild_id: int, user_id: int) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT muted FROM user_settings WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            ).fetchone()
        return bool(row["muted"]) if row else False

    def toggle_user_mute(self, guild_id: int, user_id: int) -> bool:
        new_state = not self.is_user_muted(guild_id, user_id)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO user_settings (guild_id, user_id, muted)
                VALUES (?, ?, ?)
                ON CONFLICT(guild_id, user_id) DO UPDATE SET muted = excluded.muted
                """,
                (guild_id, user_id, 1 if new_state else 0),
            )
        return new_state

    def can_award_xp(self, guild_id: int, user_id: int, cooldown_seconds: int) -> bool:
        now = time.time()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT last_award_at FROM rank_cooldowns WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            ).fetchone()
            if row and (now - float(row["last_award_at"])) < cooldown_seconds:
                return False
            conn.execute(
                """
                INSERT INTO rank_cooldowns (guild_id, user_id, last_award_at)
                VALUES (?, ?, ?)
                ON CONFLICT(guild_id, user_id) DO UPDATE SET last_award_at = excluded.last_award_at
                """,
                (guild_id, user_id, now),
            )
        return True

    def add_xp(
        self,
        guild_id: int,
        user_id: int,
        amount: int,
        period_keys: Dict[str, str],
    ) -> Tuple[int, int]:
        """Add XP to all-time and period buckets. Returns (old_level, new_level)."""
        old_xp = self.get_user_xp(guild_id, user_id, "all", "all")
        old_level = level_from_xp(old_xp)

        entries = [("all", "all")] + list(period_keys.items())
        with self._connect() as conn:
            for period_type, period_key in entries:
                conn.execute(
                    """
                    INSERT INTO xp_totals (guild_id, user_id, period_type, period_key, xp)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(guild_id, user_id, period_type, period_key)
                    DO UPDATE SET xp = xp + excluded.xp
                    """,
                    (guild_id, user_id, period_type, period_key, amount),
                )

        new_level = level_from_xp(old_xp + amount)
        return old_level, new_level

    def get_user_xp(
        self,
        guild_id: int,
        user_id: int,
        period_type: str = "all",
        period_key: str = "all",
    ) -> int:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT xp FROM xp_totals
                WHERE guild_id = ? AND user_id = ? AND period_type = ? AND period_key = ?
                """,
                (guild_id, user_id, period_type, period_key),
            ).fetchone()
        return int(row["xp"]) if row else 0

    def get_user_rank_position(
        self,
        guild_id: int,
        user_id: int,
        period_type: str = "all",
        period_key: str = "all",
    ) -> Optional[int]:
        user_xp = self.get_user_xp(guild_id, user_id, period_type, period_key)
        if user_xp <= 0:
            return None
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) + 1 AS pos FROM xp_totals
                WHERE guild_id = ? AND period_type = ? AND period_key = ? AND xp > ?
                """,
                (guild_id, period_type, period_key, user_xp),
            ).fetchone()
        return int(row["pos"]) if row else None

    def get_leaderboard(
        self,
        guild_id: int,
        period_type: str = "all",
        period_key: str = "all",
        limit: int = 10,
    ) -> List[Tuple[int, int]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT user_id, xp FROM xp_totals
                WHERE guild_id = ? AND period_type = ? AND period_key = ? AND xp > 0
                ORDER BY xp DESC
                LIMIT ?
                """,
                (guild_id, period_type, period_key, limit),
            ).fetchall()
        return [(int(r["user_id"]), int(r["xp"])) for r in rows]
