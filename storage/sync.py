import csv
import json
import os
import time
from typing import Any, Dict, List, Optional

import aiohttp
from discord.ext import commands

from eco.service import get_eco_ledger
from profile.service import get_profile_store
from rank.rankcmd import get_rank_store
from shop.service import get_shop_store


class StorageSyncError(Exception):
    """Raised when exporting or syncing data fails."""


def _export_base_dir(bot: commands.Bot) -> str:
    engine = getattr(bot, "engine", None)
    base_dir = getattr(engine, "base_dir", os.getcwd())
    config = getattr(engine, "config", {})
    rel = config.get("export_dir", "data/exports")
    path = os.path.join(base_dir, rel)
    os.makedirs(path, exist_ok=True)
    return path


def collect_guild_snapshot(bot: commands.Bot, guild_id: int) -> Dict[str, List[Dict[str, Any]]]:
    """Gather guild economy, profile, rank, and inventory rows into structured dicts."""
    eco_ledger = get_eco_ledger(bot)
    profile_store = get_profile_store(bot)
    rank_store = get_rank_store(bot)
    shop_store = get_shop_store(bot)

    with eco_ledger._connect() as conn:
        eco_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT guild_id, user_id, wallet, bank, updated_at FROM eco_accounts WHERE guild_id = ?",
                (guild_id,),
            ).fetchall()
        ]

    with profile_store._connect() as conn:
        profile_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT guild_id, user_id, original_name, nickname, bio, font, background, created_at, updated_at
                FROM profiles WHERE guild_id = ?
                """,
                (guild_id,),
            ).fetchall()
        ]

    with rank_store._connect() as conn:
        rank_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT guild_id, user_id, period_type, period_key, xp
                FROM xp_totals WHERE guild_id = ?
                """,
                (guild_id,),
            ).fetchall()
        ]

    with shop_store._connect() as conn:
        inv_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT guild_id, user_id, item_id, quantity, updated_at
                FROM user_inventory WHERE guild_id = ?
                """,
                (guild_id,),
            ).fetchall()
        ]

    return {
        "eco_accounts": eco_rows,
        "profiles": profile_rows,
        "xp_totals": rank_rows,
        "user_inventory": inv_rows,
    }


def export_csv(bot: commands.Bot, guild_id: int, out_dir: Optional[str] = None) -> List[str]:
    """Export all guild data tables to CSV files."""
    target_dir = out_dir or _export_base_dir(bot)
    os.makedirs(target_dir, exist_ok=True)
    snapshot = collect_guild_snapshot(bot, guild_id)
    written: List[str] = []

    table_headers = {
        "eco_accounts": ["guild_id", "user_id", "wallet", "bank", "updated_at"],
        "profiles": [
            "guild_id",
            "user_id",
            "original_name",
            "nickname",
            "bio",
            "font",
            "background",
            "created_at",
            "updated_at",
        ],
        "xp_totals": ["guild_id", "user_id", "period_type", "period_key", "xp"],
        "user_inventory": ["guild_id", "user_id", "item_id", "quantity", "updated_at"],
    }

    for table, rows in snapshot.items():
        file_path = os.path.join(target_dir, f"{guild_id}_{table}.csv")
        headers = table_headers[table]
        with open(file_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
            writer.writerows(rows)
        written.append(file_path)

    return written


def export_json(bot: commands.Bot, guild_id: int, out_dir: Optional[str] = None) -> str:
    """Export all guild data tables to a single JSON snapshot file."""
    target_dir = out_dir or _export_base_dir(bot)
    os.makedirs(target_dir, exist_ok=True)
    snapshot = collect_guild_snapshot(bot, guild_id)
    payload = {
        "guild_id": guild_id,
        "exported_at": time.time(),
        "tables": snapshot,
    }
    file_path = os.path.join(target_dir, f"{guild_id}_snapshot.json")
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    return file_path


async def sync_supabase(
    bot: commands.Bot,
    guild_id: int,
    supabase_url: Optional[str] = None,
    supabase_key: Optional[str] = None,
) -> Dict[str, int]:
    """Upsert guild data tables to Supabase via PostgREST."""
    url = (supabase_url or os.environ.get("SUPABASE_URL", "")).strip().rstrip("/")
    key = (supabase_key or os.environ.get("SUPABASE_KEY", "")).strip()
    if not url or not key:
        raise StorageSyncError(
            "SUPABASE_URL and SUPABASE_KEY must be set in .env to sync with Supabase."
        )

    snapshot = collect_guild_snapshot(bot, guild_id)
    conflict_keys = {
        "eco_accounts": "guild_id,user_id",
        "profiles": "guild_id,user_id",
        "xp_totals": "guild_id,user_id,period_type,period_key",
        "user_inventory": "guild_id,user_id,item_id",
    }

    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    }

    counts: Dict[str, int] = {}
    async with aiohttp.ClientSession() as session:
        for table, rows in snapshot.items():
            counts[table] = len(rows)
            if not rows:
                continue
            endpoint = f"{url}/rest/v1/{table}?on_conflict={conflict_keys[table]}"
            async with session.post(endpoint, headers=headers, json=rows) as resp:
                if resp.status >= 400:
                    body = await resp.text()
                    raise StorageSyncError(
                        f"Supabase upsert failed for '{table}' (HTTP {resp.status}): {body[:200]}"
                    )

    return counts
