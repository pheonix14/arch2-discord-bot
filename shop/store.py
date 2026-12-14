import os
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_SHOP_ITEMS = [
    (
        "font_mono",
        "Mono Terminal",
        300,
        "Clean monospace font style for your profile card.",
        "font",
        0,
        1,
    ),
    (
        "font_serif",
        "Classic Serif",
        450,
        "Editorial serif font style for your profile card.",
        "font",
        0,
        1,
    ),
    (
        "font_cyber",
        "Tech Condensed",
        650,
        "Sharp condensed font style for your profile card.",
        "font",
        0,
        1,
    ),
    (
        "bg_obsidian",
        "Obsidian Grid",
        400,
        "Dark obsidian grid background for your profile card.",
        "background",
        0,
        1,
    ),
    (
        "bg_midnight",
        "Midnight Slate",
        600,
        "Deep midnight gradient background for your profile card.",
        "background",
        0,
        1,
    ),
    (
        "bg_emerald",
        "Emerald Matrix",
        800,
        "Forest emerald geometric background for your profile card.",
        "background",
        0,
        1,
    ),
    (
        "tool_wireshark",
        "Wireshark",
        1300,
        "Scan up to 10 recently active members with > 0 AC (wallet + total balance). Limit: 1 per user.",
        "tools",
        1,
        1,
    ),
    (
        "secret_1",
        "John the Ripper",
        800,
        "Revealed Secret #1: Unlocks `rip @username` to steal 5-10% wallet AC at 40% success. Limit: 1 per user.",
        "secret",
        1,
        1,
    ),
    (
        "secret_2",
        "Secret Two",
        777,
        "Mystery element to be revealed later. Limit: 1 per user.",
        "secret",
        1,
        1,
    ),
    (
        "secret_3",
        "Secret Three",
        777,
        "Mystery element to be revealed later. Limit: 1 per user.",
        "secret",
        1,
        1,
    ),
]


class ShopError(Exception):
    """Raised when a shop operation fails validation."""


class ShopStore:
    """SQLite-backed shop catalog and user inventory store."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS shop_items (
                    item_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    price INTEGER NOT NULL CHECK(price > 0),
                    description TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT 'general',
                    max_quantity INTEGER NOT NULL DEFAULT 0,
                    enabled INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS user_inventory (
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    item_id TEXT NOT NULL,
                    quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity >= 0),
                    updated_at REAL NOT NULL DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id, item_id),
                    FOREIGN KEY (item_id) REFERENCES shop_items(item_id)
                );
                """
            )
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(shop_items)").fetchall()
            }
            if "category" not in cols:
                conn.execute(
                    "ALTER TABLE shop_items ADD COLUMN category TEXT NOT NULL DEFAULT 'general'"
                )
            if "max_quantity" not in cols:
                conn.execute(
                    "ALTER TABLE shop_items ADD COLUMN max_quantity INTEGER NOT NULL DEFAULT 0"
                )

            for item_id, name, price, desc, category, max_qty, enabled in DEFAULT_SHOP_ITEMS:
                conn.execute(
                    """
                    INSERT INTO shop_items
                        (item_id, name, price, description, category, max_quantity, enabled)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(item_id) DO UPDATE SET
                        name = excluded.name,
                        price = excluded.price,
                        description = excluded.description,
                        category = excluded.category,
                        max_quantity = excluded.max_quantity
                    """,
                    (item_id, name, price, desc, category, max_qty, enabled),
                )

    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "item_id": row["item_id"],
            "name": row["name"],
            "price": int(row["price"]),
            "description": row["description"],
            "category": row["category"],
            "max_quantity": int(row["max_quantity"]),
            "enabled": bool(row["enabled"]),
        }

    def list_items(
        self,
        only_enabled: bool = True,
        category: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if only_enabled:
            clauses.append("enabled = 1")
        if category and category != "all":
            clauses.append("category = ?")
            params.append(category)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = (
            f"SELECT item_id, name, price, description, category, max_quantity, enabled "
            f"FROM shop_items {where} "
            f"ORDER BY CASE category WHEN 'font' THEN 1 WHEN 'background' THEN 2 WHEN 'tools' THEN 3 WHEN 'secret' THEN 4 ELSE 5 END, price ASC, item_id ASC"
        )
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._row_to_item(r) for r in rows]

    def get_item(self, item_id: str) -> Optional[Dict[str, Any]]:
        clean_id = item_id.strip().lower()
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT item_id, name, price, description, category, max_quantity, enabled
                FROM shop_items
                WHERE lower(item_id) = ? OR lower(name) = ?
                """,
                (clean_id, clean_id),
            ).fetchone()
        return self._row_to_item(row) if row else None

    def add_inventory(self, guild_id: int, user_id: int, item_id: str, quantity: int) -> int:
        if quantity <= 0:
            raise ShopError("Quantity must be greater than zero.")
        now = time.time()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                item_row = conn.execute(
                    "SELECT max_quantity FROM shop_items WHERE item_id = ?",
                    (item_id,),
                ).fetchone()
                max_qty = int(item_row["max_quantity"]) if item_row else 0

                inv_row = conn.execute(
                    """
                    SELECT quantity FROM user_inventory
                    WHERE guild_id = ? AND user_id = ? AND item_id = ?
                    """,
                    (guild_id, user_id, item_id),
                ).fetchone()
                current_qty = int(inv_row["quantity"]) if inv_row else 0

                if max_qty > 0 and (current_qty + quantity) > max_qty:
                    raise ShopError(f"You can only own {max_qty} of `{item_id}`.")

                conn.execute(
                    """
                    INSERT INTO user_inventory (guild_id, user_id, item_id, quantity, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(guild_id, user_id, item_id)
                    DO UPDATE SET quantity = quantity + excluded.quantity, updated_at = excluded.updated_at
                    """,
                    (guild_id, user_id, item_id, quantity, now),
                )
                conn.execute("COMMIT")
                return current_qty + quantity
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def get_item_quantity(self, guild_id: int, user_id: int, item_id: str) -> int:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT quantity FROM user_inventory
                WHERE guild_id = ? AND user_id = ? AND item_id = ?
                """,
                (guild_id, user_id, item_id),
            ).fetchone()
        return int(row["quantity"]) if row else 0

    def get_inventory(self, guild_id: int, user_id: int) -> List[Tuple[str, str, int]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT ui.item_id, si.name, ui.quantity
                FROM user_inventory ui
                JOIN shop_items si ON si.item_id = ui.item_id
                WHERE ui.guild_id = ? AND ui.user_id = ? AND ui.quantity > 0
                ORDER BY si.category ASC, si.price ASC, ui.item_id ASC
                """,
                (guild_id, user_id),
            ).fetchall()
        return [(r["item_id"], r["name"], int(r["quantity"])) for r in rows]
