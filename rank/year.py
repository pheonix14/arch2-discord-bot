from datetime import datetime, timezone
from typing import List, Optional, Tuple

import discord

from helper import build_embed
from rank.store import RankStore

PERIOD_TYPE = "year"


def get_year_key(dt: Optional[datetime] = None) -> str:
    """Return year key, e.g. 2026."""
    current = dt or datetime.now(timezone.utc)
    return f"{current.year}"


def get_yearly_leaderboard(
    store: RankStore, guild_id: int, limit: int = 10
) -> List[Tuple[int, int]]:
    return store.get_leaderboard(guild_id, PERIOD_TYPE, get_year_key(), limit=limit)


def get_user_yearly_stats(
    store: RankStore, guild_id: int, user_id: int
) -> Tuple[int, Optional[int]]:
    key = get_year_key()
    xp = store.get_user_xp(guild_id, user_id, PERIOD_TYPE, key)
    pos = store.get_user_rank_position(guild_id, user_id, PERIOD_TYPE, key)
    return xp, pos


def build_yearly_embed(
    store: RankStore, guild: discord.Guild, limit: int = 10
) -> discord.Embed:
    key = get_year_key()
    rows = get_yearly_leaderboard(store, guild.id, limit=limit)
    if not rows:
        return build_embed(
            title=f"Yearly Leaderboard ({key})",
            description="No XP recorded for this year yet.",
        )

    lines = [
        f"#{idx} - <@{user_id}> : {xp} XP"
        for idx, (user_id, xp) in enumerate(rows, start=1)
    ]
    return build_embed(
        title=f"Yearly Leaderboard ({key})",
        description="\n".join(lines),
        footer=f"Server: {guild.name}",
    )
