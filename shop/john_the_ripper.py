import random
from typing import Any, Dict, Optional

import discord

from eco.ledger import EcoLedger, EconomyError
from eco.service import format_duration
from helper import build_embed
from shop.store import ShopStore

JOHN_THE_RIPPER_ITEM_ID = "secret_1"
JOHN_THE_RIPPER_PRICE = 800
RIP_SUCCESS_RATE = 0.40
RIP_MIN_PERCENT = 5
RIP_MAX_PERCENT = 10
DEFAULT_RIP_COOLDOWN_SECONDS = 300


def get_rip_cooldown_seconds(bot: Any, fallback: int = DEFAULT_RIP_COOLDOWN_SECONDS) -> int:
    """Read configured `!rip` cooldown seconds from bot engine config."""
    engine = getattr(bot, "engine", None)
    cfg = getattr(engine, "config", None) or {}
    try:
        return max(0, int(cfg.get("eco_rip_cooldown_seconds", fallback)))
    except (TypeError, ValueError):
        return max(0, int(fallback))


def handle_rip(
    shop_store: ShopStore,
    eco_ledger: EcoLedger,
    guild_id: int,
    thief: discord.abc.User,
    target: discord.abc.User,
    cooldown_seconds: int = DEFAULT_RIP_COOLDOWN_SECONDS,
    rng: Optional[random.Random] = None,
    prefix: str = "!",
) -> discord.Embed:
    """Execute a John the Ripper wallet steal attempt (40% success, 5-10% wallet)."""
    if shop_store.get_item_quantity(guild_id, thief.id, JOHN_THE_RIPPER_ITEM_ID) <= 0:
        return build_embed(
            title="Secret Locked",
            description=(
                f"You need to buy **John the Ripper** (`{JOHN_THE_RIPPER_ITEM_ID}`) "
                f"from `{prefix}shop` for **{JOHN_THE_RIPPER_PRICE} AC** before using `{prefix}rip`."
            ),
            color=discord.Color.red(),
        )

    if target.id == thief.id:
        return build_embed(
            title="Invalid Target",
            description="You cannot rip ArchCoins from yourself.",
            color=discord.Color.red(),
        )

    if getattr(target, "bot", False):
        return build_embed(
            title="Invalid Target",
            description="You cannot use John the Ripper on bots.",
            color=discord.Color.red(),
        )

    victim_acc = eco_ledger.get_account(guild_id, target.id)
    if victim_acc["wallet"] <= 0:
        return build_embed(
            title="Empty Wallet",
            description=f"{target.mention} has **0 AC** in their wallet to rip.",
            color=discord.Color.orange(),
        )

    cooldown = max(0, int(cooldown_seconds))
    if cooldown > 0:
        allowed, remaining = eco_ledger.check_and_set_cooldown(
            guild_id, thief.id, "rip", cooldown
        )
        if not allowed:
            return build_embed(
                title="Rip Cooldown",
                description=(
                    "John the Ripper is cooling down. "
                    f"Try again in **{format_duration(remaining)}**."
                ),
                color=discord.Color.orange(),
            )

    rand = rng or random
    roll = rand.random()
    cooldown_label = format_duration(cooldown) if cooldown > 0 else "None"

    if roll < RIP_SUCCESS_RATE:
        percent = rand.randint(RIP_MIN_PERCENT, RIP_MAX_PERCENT)
        try:
            stolen, thief_acc, victim_acc = eco_ledger.steal_wallet_percent(
                guild_id,
                target.id,
                thief.id,
                percent,
                note=f"rip:{target.id}",
            )
        except EconomyError as exc:
            return build_embed(
                title="Rip Failed",
                description=str(exc),
                color=discord.Color.red(),
            )
        return build_embed(
            title="John the Ripper - Success!",
            description=(
                f"{thief.mention} ripped **{stolen} AC** (**{percent}%**) "
                f"from {target.mention}'s wallet!"
            ),
            fields=[
                ("Your Wallet", f"{thief_acc['wallet']} AC", True),
                ("Target Wallet", f"{victim_acc['wallet']} AC", True),
                ("Success Rate", "40%", True),
            ],
            footer=f"Cooldown: {cooldown_label} | Banked savings cannot be ripped",
            color=discord.Color.green(),
        )

    return build_embed(
        title="John the Ripper - Failed!",
        description=(
            f"{thief.mention} tried to rip {target.mention}, "
            "but slipped away empty-handed (**0 AC** stolen)."
        ),
        fields=[
            ("Success Rate", "40%", True),
            ("Steal Range", "5%-10% wallet", True),
        ],
        footer=f"Cooldown: {cooldown_label}",
        color=discord.Color.red(),
    )


def run_john_the_ripper(context: Dict[str, Any]) -> Dict[str, Any]:
    """Secret #1 dispatcher invoked via `shop/secrets.py`."""
    shop_store = context.get("shop_store")
    eco_ledger = context.get("eco_ledger")
    guild_id = context.get("guild_id")
    thief = context.get("thief") or context.get("user")
    target = context.get("target")
    if (
        shop_store is not None
        and eco_ledger is not None
        and guild_id is not None
        and thief is not None
        and target is not None
    ):
        embed = handle_rip(
            shop_store=shop_store,
            eco_ledger=eco_ledger,
            guild_id=int(guild_id),
            thief=thief,
            target=target,
            cooldown_seconds=int(context.get("cooldown_seconds", DEFAULT_RIP_COOLDOWN_SECONDS)),
            rng=context.get("rng"),
            prefix=str(context.get("prefix", "!")),
        )
        return {
            "item_id": JOHN_THE_RIPPER_ITEM_ID,
            "status": "ok",
            "embed": embed,
        }
    return {
        "item_id": JOHN_THE_RIPPER_ITEM_ID,
        "status": "revealed",
        "name": "John the Ripper",
        "command": "rip",
        "success_rate": RIP_SUCCESS_RATE,
        "steal_range": [RIP_MIN_PERCENT, RIP_MAX_PERCENT],
        "context": context,
    }
