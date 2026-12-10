from datetime import datetime, timezone
from typing import List, Optional, Tuple

import discord

from helper import build_embed
from rank.store import RankStore

PERIOD_TYPE = "week"


def get_week_key(dt: Optional[datetime] = None) -> str:
    """Return ISO year-week key, e.g. 2026-W50."""
    current = dt or datetime.now(timezone.utc)
    iso_year, iso_week, _ = current.isocalendar()
    return f"{iso_year}-W{iso_week:02d}"


def get_weekly_leaderboard(
    store: RankStore, guild_id: int, limit: int = 10
) -> List[Tuple[int, int]]:
    return store.get_leaderboard(guild_id, PERIOD_TYPE, get_week_key(), limit=limit)


def get_user_weekly_stats(
    store: RankStore, guild_id: int, user_id: int
) -> Tuple[int, Optional[int]]:
    key = get_week_key()
    xp = store.get_user_xp(guild_id, user_id, PERIOD_TYPE, key)
    pos = store.get_user_rank_position(guild_id, user_id, PERIOD_TYPE, key)
    return xp, pos


def build_weekly_embed(
    store: RankStore, guild: discord.Guild, limit: int = 10
) -> discord.Embed:
    key = get_week_key()
    rows = get_weekly_leaderboard(store, guild.id, limit=limit)
    if not rows:
        return build_embed(
            title=f"Weekly Leaderboard ({key})",
            description="No XP recorded for this week yet.",
        )

    lines = [
        f"#{idx} - <@{user_id}> : {xp} XP"
        for idx, (user_id, xp) in enumerate(rows, start=1)
    ]
    return build_embed(
        title=f"Weekly Leaderboard ({key})",
        description="\n".join(lines),
        footer=f"Server: {guild.name}",
    )
