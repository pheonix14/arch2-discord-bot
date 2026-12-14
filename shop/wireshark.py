from typing import Any

import discord

from eco.ledger import EcoLedger
from eco.service import format_duration
from helper import build_embed
from shop.john_the_ripper import DEFAULT_RIP_COOLDOWN_SECONDS, JOHN_THE_RIPPER_ITEM_ID, JOHN_THE_RIPPER_PRICE
from shop.store import ShopStore

WIRESHARK_ITEM_ID = "tool_wireshark"
WIRESHARK_PRICE = 1300
WIRESHARK_LIMIT = 10
DEFAULT_WIRESHARK_COOLDOWN_SECONDS = 3600


def get_wireshark_cooldown_seconds(bot: Any, fallback: int = DEFAULT_WIRESHARK_COOLDOWN_SECONDS) -> int:
    """Read configured `!wireshark` cooldown seconds from bot engine config."""
    engine = getattr(bot, "engine", None)
    cfg = getattr(engine, "config", None) or {}
    try:
        return max(0, int(cfg.get("eco_wireshark_cooldown_seconds", fallback)))
    except (TypeError, ValueError):
        return max(0, int(fallback))


def handle_wireshark(
    shop_store: ShopStore,
    eco_ledger: EcoLedger,
    guild: discord.Guild,
    user: discord.abc.User,
    cooldown_seconds: int = DEFAULT_WIRESHARK_COOLDOWN_SECONDS,
    limit: int = WIRESHARK_LIMIT,
    prefix: str = "!",
) -> discord.Embed:
    """Scan up to `limit` recently active guild users with > 0 AC (wallet + total)."""
    if shop_store.get_item_quantity(guild.id, user.id, WIRESHARK_ITEM_ID) <= 0:
        return build_embed(
            title="Tool Locked",
            description=(
                f"You need to buy **Wireshark** (`{WIRESHARK_ITEM_ID}`) "
                f"from `{prefix}shop tools` for **{WIRESHARK_PRICE} AC** before using `{prefix}wireshark`."
            ),
            color=discord.Color.red(),
        )

    raw_rows = eco_ledger.get_active_balances(guild.id, limit=max(1, limit) * 3, min_total=1)
    active_rows = []
    for uid, total, wallet, bank, updated_at in raw_rows:
        member = guild.get_member(uid) if hasattr(guild, "get_member") else None
        if member is not None and getattr(member, "bot", False):
            continue
        active_rows.append((uid, total, wallet, bank, updated_at))
        if len(active_rows) >= limit:
            break

    if not active_rows:
        return build_embed(
            title="Wireshark - No Active Balances",
            description="No server members currently hold ArchCoins (> 0 AC) in their account.",
            color=discord.Color.orange(),
        )

    cooldown = max(0, int(cooldown_seconds))
    if cooldown > 0:
        allowed, remaining = eco_ledger.check_and_set_cooldown(
            guild.id, user.id, "wireshark", cooldown
        )
        if not allowed:
            return build_embed(
                title="Wireshark Cooldown",
                description=(
                    "Wireshark packet scanner is cooling down. "
                    f"Try again in **{format_duration(remaining)}**."
                ),
                color=discord.Color.orange(),
            )

    cooldown_label = format_duration(cooldown) if cooldown > 0 else "None"
    lines = [
        f"#{idx} - <@{uid}> — Wallet: **{wallet} AC** | Total: **{total} AC**"
        for idx, (uid, total, wallet, _bank, _updated_at) in enumerate(active_rows, start=1)
    ]
    return build_embed(
        title="Wireshark Live Balance Scan",
        description="\n".join(lines),
        footer=f"Showing {len(active_rows)} active member(s) (> 0 AC) | Cooldown: {cooldown_label}",
        color=discord.Color.blue(),
    )


def build_tools_embed(
    shop_store: ShopStore,
    eco_ledger: EcoLedger,
    guild: discord.Guild,
    user: discord.abc.User,
    prefix: str = "!",
    rip_cooldown: int = DEFAULT_RIP_COOLDOWN_SECONDS,
    wireshark_cooldown: int = DEFAULT_WIRESHARK_COOLDOWN_SECONDS,
) -> discord.Embed:
    """Build the Tools overview embed listing unlockable utility tools and status."""
    rip_owned = shop_store.get_item_quantity(guild.id, user.id, JOHN_THE_RIPPER_ITEM_ID) > 0
    ws_owned = shop_store.get_item_quantity(guild.id, user.id, WIRESHARK_ITEM_ID) > 0
    wallet = eco_ledger.get_account(guild.id, user.id)["wallet"]

    rip_status = "Owned" if rip_owned else f"Locked (`{JOHN_THE_RIPPER_PRICE} AC`)"
    ws_status = "Owned" if ws_owned else f"Locked (`{WIRESHARK_PRICE} AC`)"

    fields = [
        (
            f"John the Ripper — {rip_status}",
            (
                f"• Command: `{prefix}rip @username` (`/rip`)\n"
                f"• Price: **{JOHN_THE_RIPPER_PRICE} AC** (Secret #1 / Tool) | Cooldown: **{format_duration(rip_cooldown)}**\n"
                "• Effect: 40% chance to steal 5%–10% of a member's wallet AC."
            ),
            False,
        ),
        (
            f"Wireshark — {ws_status}",
            (
                f"• Command: `{prefix}wireshark` (`/wireshark`)\n"
                f"• Price: **{WIRESHARK_PRICE} AC** (Tools) | Cooldown: **{format_duration(wireshark_cooldown)}**\n"
                "• Effect: Scan up to 10 recently active members with > 0 AC (Wallet + Total)."
            ),
            False,
        ),
    ]
    return build_embed(
        title="Archy Tools",
        description=(
            f"Special tools purchasable with ArchCoins (Your Wallet: **{wallet} AC**).\n"
            f"Browse `{prefix}shop tools` / `{prefix}shop secret` or run `{prefix}buy <item name>`."
        ),
        fields=fields,
        footer=f"Server: {guild.name}",
        color=discord.Color.blue(),
    )
