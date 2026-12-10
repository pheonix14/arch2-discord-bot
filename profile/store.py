import os
import sqlite3
import time
from typing import Any, Dict, Optional, Tuple


class ProfileError(Exception):
    """Raised when a profile operation fails validation or profile is missing."""


class ProfileStore:
    """SQLite-backed user profiles preserving original_name across nickname changes."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS profiles (
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    original_name TEXT NOT NULL,
                    nickname TEXT,
                    bio TEXT NOT NULL DEFAULT '',
                    font TEXT NOT NULL DEFAULT 'default',
                    background TEXT NOT NULL DEFAULT 'default',
                    coins_hidden INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (guild_id, user_id)
                );
                """
            )
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(profiles)").fetchall()
            }
            if "font" not in cols:
                conn.execute(
                    "ALTER TABLE profiles ADD COLUMN font TEXT NOT NULL DEFAULT 'default'"
                )
            if "background" not in cols:
                conn.execute(
                    "ALTER TABLE profiles ADD COLUMN background TEXT NOT NULL DEFAULT 'default'"
                )
            if "coins_hidden" not in cols:
                conn.execute(
                    "ALTER TABLE profiles ADD COLUMN coins_hidden INTEGER NOT NULL DEFAULT 0"
                )

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
        keys = set(row.keys())
        return {
            "guild_id": int(row["guild_id"]),
            "user_id": int(row["user_id"]),
            "original_name": row["original_name"],
            "nickname": row["nickname"],
            "bio": row["bio"],
            "font": row["font"] if "font" in keys else "default",
            "background": row["background"] if "background" in keys else "default",
            "coins_hidden": bool(row["coins_hidden"]) if "coins_hidden" in keys else False,
            "created_at": float(row["created_at"]),
            "updated_at": float(row["updated_at"]),
        }

    def get_profile(self, guild_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM profiles WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def create_or_get_profile(
        self,
        guild_id: int,
        user_id: int,
        original_name: str,
    ) -> Tuple[bool, Dict[str, Any]]:
        """Create a profile if missing while never overwriting original_name."""
        clean_name = (original_name or "Unknown").strip()[:64]
        now = time.time()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO profiles
                    (guild_id, user_id, original_name, nickname, bio, created_at, updated_at)
                VALUES (?, ?, ?, NULL, '', ?, ?)
                """,
                (guild_id, user_id, clean_name, now, now),
            )
            created = cursor.rowcount > 0
            row = conn.execute(
                "SELECT * FROM profiles WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            ).fetchone()
        return created, self._row_to_dict(row)

    def set_nickname(
        self,
        guild_id: int,
        user_id: int,
        nickname: Optional[str],
    ) -> Dict[str, Any]:
        """Update custom nickname without touching original_name."""
        existing = self.get_profile(guild_id, user_id)
        if existing is None:
            raise ProfileError("Profile not found. Run `start` first to create your profile.")

        clean_nick: Optional[str] = None
        if nickname is not None:
            stripped = nickname.strip()
            if not stripped:
                raise ProfileError("Nickname cannot be empty.")
            if len(stripped) > 32:
                raise ProfileError("Nickname must be 32 characters or fewer.")
            clean_nick = stripped

        with self._connect() as conn:
            conn.execute(
                """
                UPDATE profiles
                SET nickname = ?, updated_at = ?
                WHERE guild_id = ? AND user_id = ?
                """,
                (clean_nick, time.time(), guild_id, user_id),
            )
            row = conn.execute(
                "SELECT * FROM profiles WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            ).fetchone()
        return self._row_to_dict(row)

    def set_bio(
        self,
        guild_id: int,
        user_id: int,
        bio: str,
    ) -> Dict[str, Any]:
        """Update profile bio without touching original_name."""
        existing = self.get_profile(guild_id, user_id)
        if existing is None:
            raise ProfileError("Profile not found. Run `start` first to create your profile.")

        clean_bio = bio.strip()
        if len(clean_bio) > 200:
            raise ProfileError("Bio must be 200 characters or fewer.")

        with self._connect() as conn:
            conn.execute(
                """
                UPDATE profiles
                SET bio = ?, updated_at = ?
                WHERE guild_id = ? AND user_id = ?
                """,
                (clean_bio, time.time(), guild_id, user_id),
            )
            row = conn.execute(
                "SELECT * FROM profiles WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            ).fetchone()
        return self._row_to_dict(row)

    def set_style(
        self,
        guild_id: int,
        user_id: int,
        font: Optional[str] = None,
        background: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Update equipped font or background without touching original_name."""
        existing = self.get_profile(guild_id, user_id)
        if existing is None:
            raise ProfileError("Profile not found. Run `start` first to create your profile.")

        new_font = font if font is not None else existing["font"]
        new_bg = background if background is not None else existing["background"]

        with self._connect() as conn:
            conn.execute(
                """
                UPDATE profiles
                SET font = ?, background = ?, updated_at = ?
                WHERE guild_id = ? AND user_id = ?
                """,
                (new_font, new_bg, time.time(), guild_id, user_id),
            )
            row = conn.execute(
                "SELECT * FROM profiles WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            ).fetchone()
        return self._row_to_dict(row)

    def toggle_coins_hidden(self, guild_id: int, user_id: int) -> bool:
        """Toggle hiding ArchCoins on the user's profile card without touching original_name."""
        existing = self.get_profile(guild_id, user_id)
        if existing is None:
            raise ProfileError("Profile not found. Run `start` or `grab` first.")

        new_state = not existing["coins_hidden"]
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE profiles
                SET coins_hidden = ?, updated_at = ?
                WHERE guild_id = ? AND user_id = ?
                """,
                (1 if new_state else 0, time.time(), guild_id, user_id),
            )
        return new_state
