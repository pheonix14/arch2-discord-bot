import os
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple


class GrabberStore:
    """SQLite-backed storage for grabber guild settings, channel state, and active drops."""

    def __init__(self, db_path: str, eco_ledger: Optional[Any] = None):
        self.db_path = db_path
        self.eco_ledger = eco_ledger
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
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

                CREATE TABLE IF NOT EXISTS grabber_active_drops (
                    channel_id INTEGER PRIMARY KEY,
                    guild_id INTEGER NOT NULL,
                    code TEXT NOT NULL,
                    amount INTEGER NOT NULL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS grabber_channel_state (
                    channel_id INTEGER PRIMARY KEY,
                    msg_count INTEGER NOT NULL DEFAULT 0,
                    last_drop_at REAL NOT NULL DEFAULT 0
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
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM grabber_active_drops WHERE guild_id = ?",
                (guild_id,),
            )

    def get_channel_state(self, channel_id: int) -> Tuple[int, float]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT msg_count, last_drop_at FROM grabber_channel_state WHERE channel_id = ?",
                (channel_id,),
            ).fetchone()
        if not row:
            return 0, 0.0
        return int(row["msg_count"]), float(row["last_drop_at"])

    def increment_channel_msg_count(self, channel_id: int) -> int:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO grabber_channel_state (channel_id, msg_count, last_drop_at)
                VALUES (?, 1, 0)
                ON CONFLICT(channel_id) DO UPDATE SET msg_count = msg_count + 1
                """,
                (channel_id,),
            )
            row = conn.execute(
                "SELECT msg_count FROM grabber_channel_state WHERE channel_id = ?",
                (channel_id,),
            ).fetchone()
        return int(row["msg_count"]) if row else 1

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
        now = time.time()
        clean_code = code.upper()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO grabber_active_drops (channel_id, guild_id, code, amount, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(channel_id) DO UPDATE SET
                    guild_id = excluded.guild_id,
                    code = excluded.code,
                    amount = excluded.amount,
                    created_at = excluded.created_at
                """,
                (channel_id, guild_id, clean_code, amount, now),
            )
            conn.execute(
                """
                INSERT INTO grabber_channel_state (channel_id, msg_count, last_drop_at)
                VALUES (?, 0, ?)
                ON CONFLICT(channel_id) DO UPDATE SET msg_count = 0, last_drop_at = excluded.last_drop_at
                """,
                (channel_id, now),
            )
        return {
            "guild_id": guild_id,
            "channel_id": channel_id,
            "code": clean_code,
            "amount": amount,
            "created_at": now,
        }

    def get_active_drop(self, channel_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT guild_id, channel_id, code, amount, created_at FROM grabber_active_drops WHERE channel_id = ?",
                (channel_id,),
            ).fetchone()
        if not row:
            return None
        return {
            "guild_id": int(row["guild_id"]),
            "channel_id": int(row["channel_id"]),
            "code": row["code"],
            "amount": int(row["amount"]),
            "created_at": float(row["created_at"]),
        }

    def pop_active_drop(self, channel_id: int) -> Optional[Dict[str, Any]]:
        conn = sqlite3.connect(self.db_path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT guild_id, channel_id, code, amount, created_at FROM grabber_active_drops WHERE channel_id = ?",
                (channel_id,),
            ).fetchone()
            if not row:
                conn.execute("COMMIT")
                return None
            conn.execute(
                "DELETE FROM grabber_active_drops WHERE channel_id = ?",
                (channel_id,),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
        return {
            "guild_id": int(row["guild_id"]),
            "channel_id": int(row["channel_id"]),
            "code": row["code"],
            "amount": int(row["amount"]),
            "created_at": float(row["created_at"]),
        }
