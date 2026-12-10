import os
from typing import Optional, Tuple

import discord
from discord.ext import commands

from eco.service import get_eco_ledger
from helper import build_embed
from profile.card import fetch_avatar_bytes, render_profile_card_png
from profile.store import ProfileError, ProfileStore
from rank.rankcmd import get_rank_store
from rank.store import level_from_xp, xp_for_level
from shop.service import get_shop_store


def get_profile_store(bot: commands.Bot) -> ProfileStore:
    """Return the shared ProfileStore attached to the bot, initializing if needed."""
    store = getattr(bot, "profile_store", None)
    if store is not None:
        return store

    engine = getattr(bot, "engine", None)
    base_dir = getattr(engine, "base_dir", os.getcwd())
    config = getattr(engine, "config", {})
    rel_db = config.get("profile_db_path", "data/profile.db")
    db_path = os.path.join(base_dir, rel_db)

    store = ProfileStore(db_path)
    bot.profile_store = store
    return store


def ensure_profile(
    bot: commands.Bot,
    guild_id: int,
    user: discord.abc.User,
) -> dict:
    """Create a profile automatically if missing while preserving original_name."""
    store = get_profile_store(bot)
    _, profile = store.create_or_get_profile(
        guild_id=guild_id,
        user_id=user.id,
        original_name=user.name,
    )
    return profile


def handle_start_profile(
    bot: commands.Bot,
    guild: Optional[discord.Guild],
    user: discord.abc.User,
    prefix: str,
) -> discord.Embed:
    """Create or resume a user's Archy 2 profile via the start command."""
    bot_name = bot.user.name if bot.user else "Archy"
    if guild is None:
        return build_embed(
            title=f"{bot_name} Ready",
            description=f"Run `{prefix}start` or `/start` inside a server to create your profile.",
        )

    store = get_profile_store(bot)
    created, profile = store.create_or_get_profile(
        guild_id=guild.id,
        user_id=user.id,
        original_name=user.name,
    )
    heading = "Profile Created" if created else "Profile Active"
    intro = (
        f"Welcome to {bot_name}, {user.mention}. Your profile has been created."
        if created
        else f"Welcome back, {user.mention}. Your profile is already active."
    )
    display = profile["nickname"] or profile["original_name"]
    return build_embed(
        title=heading,
        description=intro,
        fields=[
            ("Display Name", display, True),
            ("Original Name", profile["original_name"], True),
            (
                "Customize",
                f"`{prefix}profile nick <name>` | `{prefix}profile bio <text>` | `/profile_edit`",
                False,
            ),
            ("Commands", f"`{prefix}profile`, `{prefix}help`, `{prefix}shop`", False),
        ],
        footer=f"Server: {guild.name}",
    )


def build_profile_embed(
    bot: commands.Bot,
    guild: discord.Guild,
    target: discord.abc.User,
    prefix: str,
) -> discord.Embed:
    profile_store = get_profile_store(bot)
    profile = profile_store.get_profile(guild.id, target.id)
    if profile is None:
        return build_embed(
            title="Profile Not Found",
            description=f"{target.display_name} has not started yet. Run `{prefix}start` or `/start` first.",
        )

    eco_acc = get_eco_ledger(bot).get_account(guild.id, target.id)
    rank_store = get_rank_store(bot)
    total_xp = rank_store.get_user_xp(guild.id, target.id, "all", "all")
    level = level_from_xp(total_xp)
    inv = get_shop_store(bot).get_inventory(guild.id, target.id)
    total_items = sum(qty for _, _, qty in inv)

    display_title = profile["nickname"] or profile["original_name"]
    bio_text = profile["bio"] or "No bio set."
    bg_colors = {
        "default": 0x2B2D31,
        "bg_obsidian": 0x1E1F22,
        "bg_midnight": 0x1D2D44,
        "bg_emerald": 0x1B4332,
    }
    card_color = bg_colors.get(profile["background"], 0x2B2D31)

    return build_embed(
        title=f"Profile - {display_title}",
        description=bio_text,
        color=card_color,
        fields=[
            ("Original Name", profile["original_name"], True),
            ("Nickname", profile["nickname"] or "Not set", True),
            ("Level / XP", f"Lv {level} ({total_xp} XP)", True),
            ("Wallet", f"{eco_acc['wallet']} AC", True),
            ("Bank", f"{eco_acc['bank']} AC", True),
            ("Items Owned", f"{total_items}", True),
            ("Card Font", profile["font"], True),
            ("Card Background", profile["background"], True),
        ],
        footer=f"Server: {guild.name}",
    )


def handle_set_nickname(
    bot: commands.Bot,
    guild_id: int,
    user: discord.abc.User,
    nickname: Optional[str],
) -> discord.Embed:
    store = get_profile_store(bot)
    try:
        profile = store.set_nickname(guild_id, user.id, nickname)
    except ProfileError as exc:
        return build_embed(title="Nickname Update Failed", description=str(exc))

    if profile["nickname"] is None:
        return build_embed(
            title="Nickname Cleared",
            description=(
                f"Custom nickname cleared for {user.mention}.\n"
                f"Original name preserved: `{profile['original_name']}`"
            ),
        )
    return build_embed(
        title="Nickname Updated",
        description=(
            f"Nickname set to **{profile['nickname']}**.\n"
            f"Original name preserved: `{profile['original_name']}`"
        ),
    )


def handle_set_bio(
    bot: commands.Bot,
    guild_id: int,
    user: discord.abc.User,
    bio: str,
) -> discord.Embed:
    store = get_profile_store(bot)
    try:
        profile = store.set_bio(guild_id, user.id, bio)
    except ProfileError as exc:
        return build_embed(title="Bio Update Failed", description=str(exc))

    return build_embed(
        title="Bio Updated",
        description=profile["bio"] or "Bio cleared.",
    )


def handle_equip_style(
    bot: commands.Bot,
    guild_id: int,
    user: discord.abc.User,
    item_query: str,
) -> discord.Embed:
    """Equip an owned font or background (or reset to 'default') on a profile."""
    profile_store = get_profile_store(bot)
    shop_store = get_shop_store(bot)

    clean = item_query.strip().lower()
    if clean in ("default", "reset", "none"):
        try:
            profile_store.set_style(guild_id, user.id, font="default", background="default")
        except ProfileError as exc:
            return build_embed("Equip Failed", str(exc))
        return build_embed(
            "Profile Style Reset",
            "Profile card font and background reset to `default`.",
        )

    item = shop_store.get_item(clean)
    if item is None or item["category"] not in ("font", "background"):
        return build_embed(
            "Not Equippable",
            f"`{item_query}` is not a profile font or background.",
        )

    qty = shop_store.get_item_quantity(guild_id, user.id, item["item_id"])
    if qty <= 0:
        return build_embed(
            "Item Not Owned",
            f"You do not own **{item['name']}** (`{item['item_id']}`). Buy it in the shop first.",
        )

    try:
        if item["category"] == "font":
            profile_store.set_style(guild_id, user.id, font=item["item_id"])
        else:
            profile_store.set_style(guild_id, user.id, background=item["item_id"])
    except ProfileError as exc:
        return build_embed("Equip Failed", str(exc))

    return build_embed(
        "Profile Style Equipped",
        f"Equipped {item['category']} **{item['name']}** (`{item['item_id']}`) on your profile card.",
    )


def handle_toggle_coin_hide(
    bot: commands.Bot,
    guild_id: int,
    user: discord.abc.User,
) -> discord.Embed:
    """Toggle hiding ArchCoins on the user's PNG profile card."""
    ensure_profile(bot, guild_id, user)
    hidden = get_profile_store(bot).toggle_coins_hidden(guild_id, user.id)
    if hidden:
        return build_embed(
            "Profile Card AC Hidden",
            f"ArchCoins are now hidden on {user.mention}'s profile card.",
        )
    return build_embed(
        "Profile Card AC Visible",
        f"ArchCoins are now visible on {user.mention}'s profile card.",
    )


async def build_profile_card_file(
    bot: commands.Bot,
    guild: discord.Guild,
    target: discord.abc.User,
    prefix: str,
    auto_create: bool = False,
) -> Tuple[Optional[discord.File], Optional[discord.Embed]]:
    """Render and return the PNG profile card file (or an error embed if missing)."""
    profile_store = get_profile_store(bot)
    profile = profile_store.get_profile(guild.id, target.id)
    if profile is None:
        if auto_create:
            profile = ensure_profile(bot, guild.id, target)
        else:
            return None, build_embed(
                title="Profile Not Found",
                description=f"{target.display_name} has not started yet. Run `{prefix}start` or `{prefix}grab` first.",
            )

    eco_acc = get_eco_ledger(bot).get_account(guild.id, target.id)
    rank_store = get_rank_store(bot)
    total_xp = rank_store.get_user_xp(guild.id, target.id, "all", "all")
    level = level_from_xp(total_xp)
    prev_xp = xp_for_level(level)
    next_xp = xp_for_level(level + 1)

    engine = getattr(bot, "engine", None)
    base_dir = getattr(engine, "base_dir", os.getcwd())
    bg_path = os.path.join(base_dir, "assets", "profile_bg.jpeg")

    avatar_bytes = await fetch_avatar_bytes(target)
    display_name = profile["nickname"] or profile["original_name"]
    png_buf = render_profile_card_png(
        display_name=display_name,
        original_name=profile["original_name"],
        level=level,
        xp=total_xp,
        prev_level_xp=prev_xp,
        next_level_xp=next_xp,
        ac_total=eco_acc["total"],
        coins_hidden=profile["coins_hidden"],
        font_id=profile["font"],
        background_id=profile["background"],
        avatar_bytes=avatar_bytes,
        bg_path=bg_path,
    )
    return discord.File(png_buf, filename="profile_card.png"), None
