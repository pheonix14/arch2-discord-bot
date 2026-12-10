import os
from typing import Dict, List

import discord
from discord.ext import commands

from helper import build_embed
from rank.month import build_monthly_embed, get_month_key, get_user_monthly_stats
from rank.store import RankStore, level_from_xp, xp_for_level
from rank.week import build_weekly_embed, get_user_weekly_stats, get_week_key
from rank.year import build_yearly_embed, get_user_yearly_stats, get_year_key


def get_rank_store(bot: commands.Bot) -> RankStore:
    """Return the shared RankStore attached to the bot, initializing if needed."""
    store = getattr(bot, "rank_store", None)
    if store is not None:
        return store

    engine = getattr(bot, "engine", None)
    base_dir = getattr(engine, "base_dir", os.getcwd())
    config = getattr(engine, "config", {})
    rel_db = config.get("rank_db_path", "data/rank.db")
    db_path = os.path.join(base_dir, rel_db)

    store = RankStore(db_path)
    bot.rank_store = store
    return store


def current_period_keys() -> Dict[str, str]:
    """Return current week, month, and year period keys."""
    return {
        "week": get_week_key(),
        "month": get_month_key(),
        "year": get_year_key(),
    }


def is_rank_admin(member: discord.abc.User) -> bool:
    """Return True if the member has Manage Server or Administrator permission."""
    if not isinstance(member, discord.Member):
        return False
    perms = member.guild_permissions
    return perms.administrator or perms.manage_guild


def build_user_rank_embed(
    store: RankStore,
    guild: discord.Guild,
    target: discord.abc.User,
) -> discord.Embed:
    """Build the embed displaying a member's overall and period rank."""
    total_xp = store.get_user_xp(guild.id, target.id, "all", "all")
    overall_pos = store.get_user_rank_position(guild.id, target.id, "all", "all")
    level = level_from_xp(total_xp)
    next_level_xp = xp_for_level(level + 1)

    week_xp, week_pos = get_user_weekly_stats(store, guild.id, target.id)
    month_xp, month_pos = get_user_monthly_stats(store, guild.id, target.id)
    year_xp, year_pos = get_user_yearly_stats(store, guild.id, target.id)
    muted = store.is_user_muted(guild.id, target.id)

    return build_embed(
        title=f"Rank - {target.display_name}",
        description=f"Level {level} ({total_xp} / {next_level_xp} XP)",
        fields=[
            ("Server Rank", f"#{overall_pos}" if overall_pos else "Unranked", True),
            ("Notifications", "Muted" if muted else "Enabled", True),
            (
                "Weekly",
                f"{week_xp} XP" + (f" (#{week_pos})" if week_pos else ""),
                True,
            ),
            (
                "Monthly",
                f"{month_xp} XP" + (f" (#{month_pos})" if month_pos else ""),
                True,
            ),
            (
                "Yearly",
                f"{year_xp} XP" + (f" (#{year_pos})" if year_pos else ""),
                True,
            ),
        ],
        footer=f"Server: {guild.name}",
    )


def build_mute_toggle_embed(store: RankStore, guild_id: int, user: discord.abc.User) -> discord.Embed:
    muted = store.toggle_user_mute(guild_id, user.id)
    status = "muted" if muted else "unmuted"
    return build_embed(
        title="Rank Notifications Updated",
        description=f"Rank-up notifications for {user.mention} are now {status}.",
    )


def build_rank_start_embed(store: RankStore, guild: discord.Guild) -> discord.Embed:
    store.set_guild_enabled(guild.id, True)
    settings = store.get_guild_settings(guild.id)
    channels = settings["channels"]
    channel_note = (
        "Tracked channels: " + ", ".join(f"<#{cid}>" for cid in channels)
        if channels
        else "Tracked channels: All channels"
    )
    return build_embed(
        title="Rank System Started",
        description=f"XP tracking is now enabled in {guild.name}.\n{channel_note}",
    )


def build_rank_stop_embed(store: RankStore, guild: discord.Guild) -> discord.Embed:
    store.set_guild_enabled(guild.id, False)
    return build_embed(
        title="Rank System Stopped",
        description=f"XP tracking is now disabled in {guild.name}. Existing XP data is preserved.",
    )


def build_rank_channel_embed(
    store: RankStore,
    guild: discord.Guild,
    channel_ids: List[int],
) -> discord.Embed:
    store.set_guild_channels(guild.id, channel_ids)
    mentions = ", ".join(f"<#{cid}>" for cid in channel_ids)
    return build_embed(
        title="Rank Channels Updated",
        description=f"XP tracking is restricted to: {mentions}",
    )


def build_rank_channel_off_embed(store: RankStore, guild: discord.Guild) -> discord.Embed:
    store.set_guild_channels(guild.id, [])
    return build_embed(
        title="Rank Channel Filter Cleared",
        description=f"Channel restrictions removed in {guild.name}. XP can be earned in any channel while ranking is started.",
    )


def build_period_embed(
    period: str,
    store: RankStore,
    guild: discord.Guild,
    limit: int = 10,
) -> discord.Embed:
    if period == "week":
        return build_weekly_embed(store, guild, limit=limit)
    if period == "month":
        return build_monthly_embed(store, guild, limit=limit)
    if period == "year":
        return build_yearly_embed(store, guild, limit=limit)
    raise ValueError(f"Unsupported period: {period}")
