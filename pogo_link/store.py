import os
import sqlite3
import time
from typing import Any, Dict, List, Optional

_UNSET = object()


class PogoLinkError(Exception):
    """Raised when a Pogo ID link operation fails validation or conflicts."""


def normalize_pogo_id(raw: str) -> str:
    """Validate and normalize a Pogo Member ID (e.g. 'bcl-aot-0154' -> 'BCL-AOT-0154')."""
    clean = str(raw or "").strip().upper()
    if not clean or len(clean) < 2 or len(clean) > 64 or any(ch.isspace() for ch in clean):
        raise PogoLinkError(
            "Pogo ID must be 2-64 non-whitespace characters (e.g. `BCL-AOT-0154`)."
        )
    return clean


class PogoStore:
    """SQLite-backed storage for PogoBot settings, user links, and reward deduplication."""

    def __init__(self, db_path: str, default_reward: int = 250):
        self.db_path = db_path
        self.default_reward = default_reward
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
                CREATE TABLE IF NOT EXISTS pogo_settings (
                    guild_id INTEGER PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    reward_amount INTEGER NOT NULL DEFAULT 250,
                    pogo_bot_id INTEGER,
                    announce INTEGER NOT NULL DEFAULT 1,
                    announce_channel_id INTEGER
                );

                CREATE TABLE IF NOT EXISTS pogo_rewards (
                    message_id INTEGER PRIMARY KEY,
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    project_number INTEGER NOT NULL,
                    amount INTEGER NOT NULL,
                    awarded_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS pogo_user_links (
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    pogo_id TEXT NOT NULL,
                    pogo_name TEXT,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (guild_id, user_id),
                    UNIQUE (guild_id, pogo_id)
                );
                """
            )
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(pogo_settings)").fetchall()
            }
            if "announce" not in cols:
                conn.execute(
                    "ALTER TABLE pogo_settings ADD COLUMN announce INTEGER NOT NULL DEFAULT 1"
                )
            if "announce_channel_id" not in cols:
                conn.execute(
                    "ALTER TABLE pogo_settings ADD COLUMN announce_channel_id INTEGER"
                )

    def get_settings(self, guild_id: int) -> Dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT enabled, reward_amount, pogo_bot_id, announce, announce_channel_id
                FROM pogo_settings WHERE guild_id = ?
                """,
                (guild_id,),
            ).fetchone()
        if not row:
            return {
                "enabled": True,
                "reward_amount": self.default_reward,
                "pogo_bot_id": None,
                "announce": True,
                "announce_channel_id": None,
            }
        return {
            "enabled": bool(row["enabled"]),
            "reward_amount": int(row["reward_amount"]),
            "pogo_bot_id": int(row["pogo_bot_id"]) if row["pogo_bot_id"] is not None else None,
            "announce": bool(row["announce"]),
            "announce_channel_id": int(row["announce_channel_id"])
            if row["announce_channel_id"] is not None
            else None,
        }

    def _upsert_settings(
        self,
        guild_id: int,
        *,
        enabled: Any = _UNSET,
        reward_amount: Any = _UNSET,
        pogo_bot_id: Any = _UNSET,
        announce: Any = _UNSET,
        announce_channel_id: Any = _UNSET,
    ) -> Dict[str, Any]:
        current = self.get_settings(guild_id)
        new_enabled = current["enabled"] if enabled is _UNSET else bool(enabled)
        new_reward = current["reward_amount"] if reward_amount is _UNSET else int(reward_amount)
        new_bot_id = current["pogo_bot_id"] if pogo_bot_id is _UNSET else pogo_bot_id
        new_announce = current["announce"] if announce is _UNSET else bool(announce)
        new_ch_id = (
            current["announce_channel_id"]
            if announce_channel_id is _UNSET
            else announce_channel_id
        )

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO pogo_settings (
                    guild_id, enabled, reward_amount, pogo_bot_id, announce, announce_channel_id
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET
                    enabled = excluded.enabled,
                    reward_amount = excluded.reward_amount,
                    pogo_bot_id = excluded.pogo_bot_id,
                    announce = excluded.announce,
                    announce_channel_id = excluded.announce_channel_id
                """,
                (
                    guild_id,
                    1 if new_enabled else 0,
                    new_reward,
                    new_bot_id,
                    1 if new_announce else 0,
                    new_ch_id,
                ),
            )
        return self.get_settings(guild_id)

    def set_enabled(self, guild_id: int, enabled: bool) -> bool:
        return bool(self._upsert_settings(guild_id, enabled=enabled)["enabled"])

    def set_reward_amount(self, guild_id: int, amount: int) -> int:
        return int(self._upsert_settings(guild_id, reward_amount=amount)["reward_amount"])

    def set_pogo_bot_id(self, guild_id: int, bot_id: Optional[int]) -> None:
        self._upsert_settings(guild_id, pogo_bot_id=bot_id)

    def set_announce(self, guild_id: int, announce: bool) -> bool:
        return bool(self._upsert_settings(guild_id, announce=announce)["announce"])

    def set_announce_channel(self, guild_id: int, channel_id: Optional[int]) -> Optional[int]:
        return self._upsert_settings(guild_id, announce_channel_id=channel_id)[
            "announce_channel_id"
        ]

    @staticmethod
    def _row_to_link(row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "guild_id": int(row["guild_id"]),
            "user_id": int(row["user_id"]),
            "pogo_id": row["pogo_id"],
            "pogo_name": row["pogo_name"],
            "updated_at": float(row["updated_at"]),
        }

    def set_user_pogo_id(
        self,
        guild_id: int,
        user_id: int,
        pogo_id: str,
        pogo_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        clean_id = normalize_pogo_id(pogo_id)
        clean_name = pogo_name.strip() if pogo_name and pogo_name.strip() else None
        now = time.time()
        with self._connect() as conn:
            owner = conn.execute(
                """
                SELECT user_id FROM pogo_user_links
                WHERE guild_id = ? AND pogo_id = ?
                """,
                (guild_id, clean_id),
            ).fetchone()
            if owner and int(owner["user_id"]) != int(user_id):
                raise PogoLinkError(
                    f"Pogo ID `{clean_id}` is already linked to <@{int(owner['user_id'])}>."
                )

            existing = conn.execute(
                """
                SELECT pogo_id, pogo_name FROM pogo_user_links
                WHERE guild_id = ? AND user_id = ?
                """,
                (guild_id, user_id),
            ).fetchone()
            if clean_name is None and existing and existing["pogo_id"] == clean_id:
                clean_name = existing["pogo_name"]

            conn.execute(
                """
                INSERT INTO pogo_user_links (guild_id, user_id, pogo_id, pogo_name, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(guild_id, user_id) DO UPDATE SET
                    pogo_id = excluded.pogo_id,
                    pogo_name = excluded.pogo_name,
                    updated_at = excluded.updated_at
                """,
                (guild_id, user_id, clean_id, clean_name, now),
            )
            row = conn.execute(
                "SELECT * FROM pogo_user_links WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            ).fetchone()
        return self._row_to_link(row)

    def clear_user_pogo_id(self, guild_id: int, user_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM pogo_user_links WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )
        return cur.rowcount > 0

    def admin_unlink(self, guild_id: int, *, user_id: Optional[int] = None, pogo_id: Optional[str] = None) -> int:
        with self._connect() as conn:
            if user_id is not None:
                cur = conn.execute(
                    "DELETE FROM pogo_user_links WHERE guild_id = ? AND user_id = ?",
                    (guild_id, user_id),
                )
                return cur.rowcount
            if pogo_id is not None:
                clean_id = pogo_id.strip().upper()
                cur = conn.execute(
                    "DELETE FROM pogo_user_links WHERE guild_id = ? AND pogo_id = ?",
                    (guild_id, clean_id),
                )
                return cur.rowcount
        return 0

    def get_user_link(self, guild_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM pogo_user_links WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            ).fetchone()
        return self._row_to_link(row) if row else None

    def get_link_by_pogo_id(self, guild_id: int, pogo_id: str) -> Optional[Dict[str, Any]]:
        clean_id = str(pogo_id or "").strip().upper()
        if not clean_id:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM pogo_user_links WHERE guild_id = ? AND pogo_id = ?",
                (guild_id, clean_id),
            ).fetchone()
        return self._row_to_link(row) if row else None

    def get_link_by_pogo_name(self, guild_id: int, pogo_name: str) -> Optional[Dict[str, Any]]:
        clean_name = str(pogo_name or "").strip().lower()
        if not clean_name:
            return None
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM pogo_user_links
                WHERE guild_id = ? AND lower(trim(coalesce(pogo_name, ''))) = ?
                """,
                (guild_id, clean_name),
            ).fetchall()
        if len(rows) != 1:
            return None
        return self._row_to_link(rows[0])

    def update_pogo_name(self, guild_id: int, user_id: int, pogo_name: str) -> None:
        clean_name = str(pogo_name or "").strip()
        if not clean_name:
            return
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE pogo_user_links
                SET pogo_name = ?, updated_at = ?
                WHERE guild_id = ? AND user_id = ?
                """,
                (clean_name, time.time(), guild_id, user_id),
            )

    def list_user_links(self, guild_id: int) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM pogo_user_links WHERE guild_id = ? ORDER BY pogo_id ASC",
                (guild_id,),
            ).fetchall()
        return [self._row_to_link(r) for r in rows]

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
