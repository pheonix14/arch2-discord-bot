import os
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple


class GrabberStore:
    """SQLite-backed storage for grabber guild settings and active drops."""

    def __init__(self, db_path: str, eco_ledger: Optional[Any] = None):
        self.db_path = db_path
        self.eco_ledger = eco_ledger
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self.active_drops: Dict[int, Dict[str, Any]] = {}
        self.channel_msg_counts: Dict[int, int] = {}
        self.channel_last_drop: Dict[int, float] = {}
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS grabber_settings (
                    guild_id INTEGER PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS grabber_balances (
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    balance INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id)
                );
                """
            )

    def is_enabled(self, guild_id: int) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT enabled FROM grabber_settings WHERE guild_id = ?",
                (guild_id,),
            ).fetchone()
        return bool(row["enabled"]) if row else False

    def set_enabled(self, guild_id: int, enabled: bool) -> bool:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO grabber_settings (guild_id, enabled)
                VALUES (?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET enabled = excluded.enabled
                """,
                (guild_id, 1 if enabled else 0),
            )
        if not enabled:
            self.clear_guild_drops(guild_id)
        return enabled

    def toggle_enabled(self, guild_id: int) -> bool:
        new_state = not self.is_enabled(guild_id)
        return self.set_enabled(guild_id, new_state)

    def clear_guild_drops(self, guild_id: int) -> None:
        to_remove = [
            ch_id
            for ch_id, drop in self.active_drops.items()
            if drop.get("guild_id") == guild_id
        ]
        for ch_id in to_remove:
            self.active_drops.pop(ch_id, None)

    def get_balance(self, guild_id: int, user_id: int) -> int:
        if self.eco_ledger is not None:
            return int(self.eco_ledger.get_account(guild_id, user_id)["wallet"])
        with self._connect() as conn:
            row = conn.execute(
                "SELECT balance FROM grabber_balances WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            ).fetchone()
        return int(row["balance"]) if row else 0

    def add_balance(
        self,
        guild_id: int,
        user_id: int,
        amount: int,
        tx_type: str = "grabber_drop",
        note: str = "",
    ) -> int:
        if self.eco_ledger is not None:
            acc = self.eco_ledger.credit(
                guild_id=guild_id,
                user_id=user_id,
                amount=amount,
                tx_type=tx_type,
                note=note,
            )
            return int(acc["wallet"])
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO grabber_balances (guild_id, user_id, balance)
                VALUES (?, ?, ?)
                ON CONFLICT(guild_id, user_id) DO UPDATE SET balance = balance + excluded.balance
                """,
                (guild_id, user_id, amount),
            )
        return self.get_balance(guild_id, user_id)

    def get_top_balances(self, guild_id: int, limit: int = 10) -> List[Tuple[int, int]]:
        if self.eco_ledger is not None:
            return [
                (uid, total)
                for uid, total, _, _ in self.eco_ledger.get_leaderboard(guild_id, limit=limit)
            ]
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT user_id, balance FROM grabber_balances
                WHERE guild_id = ? AND balance > 0
                ORDER BY balance DESC
                LIMIT ?
                """,
                (guild_id, limit),
            ).fetchall()
        return [(int(r["user_id"]), int(r["balance"])) for r in rows]

    def create_drop(self, guild_id: int, channel_id: int, code: str, amount: int) -> Dict[str, Any]:
        drop = {
            "guild_id": guild_id,
            "channel_id": channel_id,
            "code": code.upper(),
            "amount": amount,
            "created_at": time.time(),
        }
        self.active_drops[channel_id] = drop
        self.channel_msg_counts[channel_id] = 0
        self.channel_last_drop[channel_id] = drop["created_at"]
        return drop

    def get_active_drop(self, channel_id: int) -> Optional[Dict[str, Any]]:
        return self.active_drops.get(channel_id)

    def pop_active_drop(self, channel_id: int) -> Optional[Dict[str, Any]]:
        return self.active_drops.pop(channel_id, None)
