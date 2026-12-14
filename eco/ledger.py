import os
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple

MAX_AMOUNT = 1_000_000_000


class EconomyError(Exception):
    """Raised when an economy operation fails validation or balance checks."""


class EcoLedger:
    """Atomic, SQLite-backed unified economy ledger with audit logging."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS eco_accounts (
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    wallet INTEGER NOT NULL DEFAULT 0 CHECK(wallet >= 0),
                    bank INTEGER NOT NULL DEFAULT 0 CHECK(bank >= 0),
                    updated_at REAL NOT NULL DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id)
                );

                CREATE TABLE IF NOT EXISTS eco_cooldowns (
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    available_at REAL NOT NULL,
                    PRIMARY KEY (guild_id, user_id, action)
                );

                CREATE TABLE IF NOT EXISTS eco_transactions (
                    tx_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    from_user_id INTEGER,
                    to_user_id INTEGER,
                    amount INTEGER NOT NULL CHECK(amount > 0),
                    tx_type TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL
                );
                """
            )

    @staticmethod
    def _validate_positive_amount(amount: Any) -> int:
        if isinstance(amount, bool) or not isinstance(amount, int):
            raise EconomyError("Amount must be a whole integer.")
        if amount <= 0:
            raise EconomyError("Amount must be greater than zero.")
        if amount > MAX_AMOUNT:
            raise EconomyError(f"Amount exceeds maximum limit ({MAX_AMOUNT}).")
        return amount

    @staticmethod
    def _ensure_account(conn: sqlite3.Connection, guild_id: int, user_id: int) -> None:
        conn.execute(
            """
            INSERT OR IGNORE INTO eco_accounts (guild_id, user_id, wallet, bank, updated_at)
            VALUES (?, ?, 0, 0, ?)
            """,
            (guild_id, user_id, time.time()),
        )

    @staticmethod
    def _record_tx(
        conn: sqlite3.Connection,
        guild_id: int,
        from_user_id: Optional[int],
        to_user_id: Optional[int],
        amount: int,
        tx_type: str,
        note: str = "",
    ) -> None:
        conn.execute(
            """
            INSERT INTO eco_transactions
                (guild_id, from_user_id, to_user_id, amount, tx_type, note, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (guild_id, from_user_id, to_user_id, amount, tx_type, note, time.time()),
        )

    def get_account(self, guild_id: int, user_id: int) -> Dict[str, int]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT wallet, bank FROM eco_accounts WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            ).fetchone()
        if not row:
            return {"wallet": 0, "bank": 0, "total": 0}
        wallet = int(row["wallet"])
        bank = int(row["bank"])
        return {"wallet": wallet, "bank": bank, "total": wallet + bank}

    def credit(
        self,
        guild_id: int,
        user_id: int,
        amount: int,
        tx_type: str,
        note: str = "",
    ) -> Dict[str, int]:
        amt = self._validate_positive_amount(amount)
        now = time.time()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                self._ensure_account(conn, guild_id, user_id)
                conn.execute(
                    """
                    UPDATE eco_accounts
                    SET wallet = wallet + ?, updated_at = ?
                    WHERE guild_id = ? AND user_id = ?
                    """,
                    (amt, now, guild_id, user_id),
                )
                self._record_tx(conn, guild_id, None, user_id, amt, tx_type, note)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return self.get_account(guild_id, user_id)

    def debit(
        self,
        guild_id: int,
        user_id: int,
        amount: int,
        tx_type: str,
        note: str = "",
    ) -> Dict[str, int]:
        amt = self._validate_positive_amount(amount)
        now = time.time()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                self._ensure_account(conn, guild_id, user_id)
                row = conn.execute(
                    "SELECT wallet FROM eco_accounts WHERE guild_id = ? AND user_id = ?",
                    (guild_id, user_id),
                ).fetchone()
                wallet = int(row["wallet"]) if row else 0
                if wallet < amt:
                    raise EconomyError("Insufficient wallet balance.")
                conn.execute(
                    """
                    UPDATE eco_accounts
                    SET wallet = wallet - ?, updated_at = ?
                    WHERE guild_id = ? AND user_id = ?
                    """,
                    (amt, now, guild_id, user_id),
                )
                self._record_tx(conn, guild_id, user_id, None, amt, tx_type, note)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return self.get_account(guild_id, user_id)

    def transfer(
        self,
        guild_id: int,
        from_user_id: int,
        to_user_id: int,
        amount: int,
        note: str = "player_transfer",
    ) -> Tuple[Dict[str, int], Dict[str, int]]:
        if from_user_id == to_user_id:
            raise EconomyError("You cannot transfer ArchCoins to yourself.")
        amt = self._validate_positive_amount(amount)
        now = time.time()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                self._ensure_account(conn, guild_id, from_user_id)
                self._ensure_account(conn, guild_id, to_user_id)
                row = conn.execute(
                    "SELECT wallet FROM eco_accounts WHERE guild_id = ? AND user_id = ?",
                    (guild_id, from_user_id),
                ).fetchone()
                sender_wallet = int(row["wallet"]) if row else 0
                if sender_wallet < amt:
                    raise EconomyError("Insufficient wallet balance.")

                conn.execute(
                    """
                    UPDATE eco_accounts
                    SET wallet = wallet - ?, updated_at = ?
                    WHERE guild_id = ? AND user_id = ?
                    """,
                    (amt, now, guild_id, from_user_id),
                )
                conn.execute(
                    """
                    UPDATE eco_accounts
                    SET wallet = wallet + ?, updated_at = ?
                    WHERE guild_id = ? AND user_id = ?
                    """,
                    (amt, now, guild_id, to_user_id),
                )
                self._record_tx(
                    conn, guild_id, from_user_id, to_user_id, amt, "transfer", note
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return (
            self.get_account(guild_id, from_user_id),
            self.get_account(guild_id, to_user_id),
        )

    def steal_wallet_percent(
        self,
        guild_id: int,
        victim_id: int,
        thief_id: int,
        percent: int,
        note: str = "john_the_ripper",
    ) -> Tuple[int, Dict[str, int], Dict[str, int]]:
        """Atomically steal `percent`% (min 1 AC, capped at wallet) of victim's wallet."""
        if victim_id == thief_id:
            raise EconomyError("You cannot target yourself.")
        if percent <= 0 or percent > 100:
            raise EconomyError("Steal percentage must be between 1 and 100.")
        now = time.time()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                self._ensure_account(conn, guild_id, victim_id)
                self._ensure_account(conn, guild_id, thief_id)
                row = conn.execute(
                    "SELECT wallet FROM eco_accounts WHERE guild_id = ? AND user_id = ?",
                    (guild_id, victim_id),
                ).fetchone()
                victim_wallet = int(row["wallet"]) if row else 0
                if victim_wallet <= 0:
                    raise EconomyError("Target's wallet is empty.")

                stolen = max(1, min(victim_wallet, (victim_wallet * percent) // 100))
                conn.execute(
                    """
                    UPDATE eco_accounts
                    SET wallet = wallet - ?, updated_at = ?
                    WHERE guild_id = ? AND user_id = ?
                    """,
                    (stolen, now, guild_id, victim_id),
                )
                conn.execute(
                    """
                    UPDATE eco_accounts
                    SET wallet = wallet + ?, updated_at = ?
                    WHERE guild_id = ? AND user_id = ?
                    """,
                    (stolen, now, guild_id, thief_id),
                )
                self._record_tx(conn, guild_id, victim_id, thief_id, stolen, "rip", note)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return (
            stolen,
            self.get_account(guild_id, thief_id),
            self.get_account(guild_id, victim_id),
        )

    def deposit(self, guild_id: int, user_id: int, amount: Optional[int]) -> Tuple[int, Dict[str, int]]:
        """Move ArchCoins from wallet to bank. If amount is None, deposits entire wallet."""
        now = time.time()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                self._ensure_account(conn, guild_id, user_id)
                row = conn.execute(
                    "SELECT wallet FROM eco_accounts WHERE guild_id = ? AND user_id = ?",
                    (guild_id, user_id),
                ).fetchone()
                wallet = int(row["wallet"]) if row else 0
                amt = wallet if amount is None else self._validate_positive_amount(amount)
                if amt <= 0:
                    raise EconomyError("Your wallet is empty.")
                if wallet < amt:
                    raise EconomyError("Insufficient wallet balance.")

                conn.execute(
                    """
                    UPDATE eco_accounts
                    SET wallet = wallet - ?, bank = bank + ?, updated_at = ?
                    WHERE guild_id = ? AND user_id = ?
                    """,
                    (amt, amt, now, guild_id, user_id),
                )
                self._record_tx(conn, guild_id, user_id, user_id, amt, "deposit", "bank_deposit")
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return amt, self.get_account(guild_id, user_id)

    def withdraw(self, guild_id: int, user_id: int, amount: Optional[int]) -> Tuple[int, Dict[str, int]]:
        """Move ArchCoins from bank to wallet. If amount is None, withdraws entire bank."""
        now = time.time()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                self._ensure_account(conn, guild_id, user_id)
                row = conn.execute(
                    "SELECT bank FROM eco_accounts WHERE guild_id = ? AND user_id = ?",
                    (guild_id, user_id),
                ).fetchone()
                bank = int(row["bank"]) if row else 0
                amt = bank if amount is None else self._validate_positive_amount(amount)
                if amt <= 0:
                    raise EconomyError("Your bank is empty.")
                if bank < amt:
                    raise EconomyError("Insufficient bank balance.")

                conn.execute(
                    """
                    UPDATE eco_accounts
                    SET bank = bank - ?, wallet = wallet + ?, updated_at = ?
                    WHERE guild_id = ? AND user_id = ?
                    """,
                    (amt, amt, now, guild_id, user_id),
                )
                self._record_tx(conn, guild_id, user_id, user_id, amt, "withdraw", "bank_withdraw")
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return amt, self.get_account(guild_id, user_id)

    def reset_account(self, guild_id: int, user_id: int, note: str = "admin_reset") -> None:
        now = time.time()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                acc = self.get_account(guild_id, user_id)
                total = acc["total"]
                conn.execute(
                    """
                    INSERT INTO eco_accounts (guild_id, user_id, wallet, bank, updated_at)
                    VALUES (?, ?, 0, 0, ?)
                    ON CONFLICT(guild_id, user_id)
                    DO UPDATE SET wallet = 0, bank = 0, updated_at = excluded.updated_at
                    """,
                    (guild_id, user_id, now),
                )
                if total > 0:
                    self._record_tx(conn, guild_id, user_id, None, total, "admin_reset", note)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def claim_cooldown_reward(
        self,
        guild_id: int,
        user_id: int,
        action: str,
        cooldown_seconds: int,
        amount: int,
        note: str = "",
    ) -> Tuple[bool, int, Dict[str, int]]:
        """Atomically check persistent cooldown and credit reward if ready.

        Returns (claimed, retry_after_seconds, account).
        """
        amt = self._validate_positive_amount(amount)
        now = time.time()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    """
                    SELECT available_at FROM eco_cooldowns
                    WHERE guild_id = ? AND user_id = ? AND action = ?
                    """,
                    (guild_id, user_id, action),
                ).fetchone()
                if row and float(row["available_at"]) > now:
                    retry_after = max(1, int(float(row["available_at"]) - now))
                    conn.execute("ROLLBACK")
                    return False, retry_after, self.get_account(guild_id, user_id)

                next_at = now + cooldown_seconds
                conn.execute(
                    """
                    INSERT INTO eco_cooldowns (guild_id, user_id, action, available_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(guild_id, user_id, action)
                    DO UPDATE SET available_at = excluded.available_at
                    """,
                    (guild_id, user_id, action, next_at),
                )
                self._ensure_account(conn, guild_id, user_id)
                conn.execute(
                    """
                    UPDATE eco_accounts
                    SET wallet = wallet + ?, updated_at = ?
                    WHERE guild_id = ? AND user_id = ?
                    """,
                    (amt, now, guild_id, user_id),
                )
                self._record_tx(conn, guild_id, None, user_id, amt, action, note)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return True, 0, self.get_account(guild_id, user_id)

    def check_and_set_cooldown(
        self,
        guild_id: int,
        user_id: int,
        action: str,
        cooldown_seconds: int,
    ) -> Tuple[bool, int]:
        """Atomically check and consume a persistent cooldown without crediting."""
        now = time.time()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    """
                    SELECT available_at FROM eco_cooldowns
                    WHERE guild_id = ? AND user_id = ? AND action = ?
                    """,
                    (guild_id, user_id, action),
                ).fetchone()
                if row and float(row["available_at"]) > now:
                    retry_after = max(1, int(float(row["available_at"]) - now))
                    conn.execute("ROLLBACK")
                    return False, retry_after

                conn.execute(
                    """
                    INSERT INTO eco_cooldowns (guild_id, user_id, action, available_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(guild_id, user_id, action)
                    DO UPDATE SET available_at = excluded.available_at
                    """,
                    (guild_id, user_id, action, now + cooldown_seconds),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return True, 0

    def get_leaderboard(self, guild_id: int, limit: int = 10) -> List[Tuple[int, int, int, int]]:
        """Return [(user_id, total, wallet, bank)] sorted by total descending."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT user_id, wallet, bank, (wallet + bank) AS total
                FROM eco_accounts
                WHERE guild_id = ? AND (wallet + bank) > 0
                ORDER BY total DESC
                LIMIT ?
                """,
                (guild_id, limit),
            ).fetchall()
        return [
            (int(r["user_id"]), int(r["total"]), int(r["wallet"]), int(r["bank"]))
            for r in rows
        ]

    def get_active_balances(
        self,
        guild_id: int,
        limit: int = 10,
        min_total: int = 1,
    ) -> List[Tuple[int, int, int, int, float]]:
        """Return [(user_id, total, wallet, bank, updated_at)] ordered by recent activity."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT user_id, wallet, bank, (wallet + bank) AS total, updated_at
                FROM eco_accounts
                WHERE guild_id = ? AND (wallet + bank) >= ?
                ORDER BY updated_at DESC, rowid DESC, total DESC
                LIMIT ?
                """,
                (guild_id, int(min_total), int(limit)),
            ).fetchall()
        return [
            (
                int(r["user_id"]),
                int(r["total"]),
                int(r["wallet"]),
                int(r["bank"]),
                float(r["updated_at"]),
            )
            for r in rows
        ]
