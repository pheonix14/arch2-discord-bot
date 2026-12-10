import os
import sqlite3
import time
from typing import Any, Dict, Optional


class PogoStore:
    """SQLite-backed storage for PogoBot link settings and reward deduplication."""

    def __init__(self, db_path: str, default_reward: int = 250):
        self.db_path = db_path
        self.default_reward = default_reward
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS pogo_settings (
                    guild_id INTEGER PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    reward_amount INTEGER NOT NULL DEFAULT 250,
                    pogo_bot_id INTEGER
                );

                CREATE TABLE IF NOT EXISTS pogo_rewards (
                    message_id INTEGER PRIMARY KEY,
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    project_number INTEGER NOT NULL,
                    amount INTEGER NOT NULL,
                    awarded_at REAL NOT NULL
                );
                """
            )

    def get_settings(self, guild_id: int) -> Dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT enabled, reward_amount, pogo_bot_id FROM pogo_settings WHERE guild_id = ?",
                (guild_id,),
            ).fetchone()
        if not row:
            return {
                "enabled": True,
                "reward_amount": self.default_reward,
                "pogo_bot_id": None,
            }
        return {
            "enabled": bool(row["enabled"]),
            "reward_amount": int(row["reward_amount"]),
            "pogo_bot_id": int(row["pogo_bot_id"]) if row["pogo_bot_id"] is not None else None,
        }

    def set_enabled(self, guild_id: int, enabled: bool) -> bool:
        current = self.get_settings(guild_id)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO pogo_settings (guild_id, enabled, reward_amount, pogo_bot_id)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET enabled = excluded.enabled
                """,
                (
                    guild_id,
                    1 if enabled else 0,
                    current["reward_amount"],
                    current["pogo_bot_id"],
                ),
            )
        return enabled

    def set_reward_amount(self, guild_id: int, amount: int) -> int:
        current = self.get_settings(guild_id)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO pogo_settings (guild_id, enabled, reward_amount, pogo_bot_id)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET reward_amount = excluded.reward_amount
                """,
                (
                    guild_id,
                    1 if current["enabled"] else 0,
                    amount,
                    current["pogo_bot_id"],
                ),
            )
        return amount

    def set_pogo_bot_id(self, guild_id: int, bot_id: Optional[int]) -> None:
        current = self.get_settings(guild_id)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO pogo_settings (guild_id, enabled, reward_amount, pogo_bot_id)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET pogo_bot_id = excluded.pogo_bot_id
                """,
                (
                    guild_id,
                    1 if current["enabled"] else 0,
                    current["reward_amount"],
                    bot_id,
                ),
            )

    def has_message_reward(self, message_id: int) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM pogo_rewards WHERE message_id = ?",
                (message_id,),
            ).fetchone()
        return row is not None

    def record_reward(
        self,
        message_id: int,
        guild_id: int,
        user_id: int,
        project_number: int,
        amount: int,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO pogo_rewards
                    (message_id, guild_id, user_id, project_number, amount, awarded_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (message_id, guild_id, user_id, project_number, amount, time.time()),
            )
