import os
import random
import time
from typing import Any, Dict, Tuple

import discord
from discord.ext import commands

from eco.service import get_eco_ledger
from grabber.store import GrabberStore
from helper import build_embed


def get_grabber_store(bot: commands.Bot) -> GrabberStore:
    """Return the shared GrabberStore attached to the bot, initializing if needed."""
    store = getattr(bot, "grabber_store", None)
    if store is not None:
        return store

    engine = getattr(bot, "engine", None)
    base_dir = getattr(engine, "base_dir", os.getcwd())
    config = getattr(engine, "config", {})
    rel_db = config.get("grabber_db_path", "data/grabber.db")
    db_path = os.path.join(base_dir, rel_db)

    eco_ledger = get_eco_ledger(bot)
    store = GrabberStore(db_path, eco_ledger=eco_ledger)
    bot.grabber_store = store
    return store


def generate_drop_code(length: int = 6) -> str:
    """Generate a readable uppercase alphanumeric grab code."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(random.choices(alphabet, k=length))


def should_spawn_drop(
    store: GrabberStore,
    guild_id: int,
    channel_id: int,
    min_messages: int,
    cooldown_seconds: int,
    drop_chance: float,
) -> bool:
    """Record channel activity and decide whether to spawn a money drop."""
    if not store.is_enabled(guild_id):
        return False
    if store.get_active_drop(channel_id) is not None:
        return False

    count = store.channel_msg_counts.get(channel_id, 0) + 1
    store.channel_msg_counts[channel_id] = count

    if count < min_messages:
        return False

    last_drop = store.channel_last_drop.get(channel_id, 0.0)
    if time.time() - last_drop < cooldown_seconds:
        return False

    return random.random() < drop_chance


def spawn_drop(
    store: GrabberStore,
    guild_id: int,
    channel_id: int,
    amount_min: int,
    amount_max: int,
) -> Dict[str, Any]:
    """Create and register a new random money drop in the channel."""
    amount = random.randint(amount_min, amount_max)
    code = generate_drop_code()
    return store.create_drop(guild_id, channel_id, code, amount)


def build_drop_embed(amount: int, code: str, prefix: str) -> discord.Embed:
    """Build the announcement embed when money drops in chat."""
    return build_embed(
        title="Money Dropped",
        description=(
            f"Someone dropped {amount} AC.\n"
            f"Type `{prefix}grab {code}` or `/grab {code}` to claim it."
        ),
        fields=[
            ("Amount", f"{amount}", True),
            ("Code", f"`{code}`", True),
        ],
    )


def claim_drop(
    store: GrabberStore,
    guild_id: int,
    channel_id: int,
    user: discord.abc.User,
    code: str,
) -> Tuple[bool, discord.Embed]:
    """Attempt to claim an active drop in the channel using the supplied code."""
    active = store.get_active_drop(channel_id)
    if active is None:
        return False, build_embed(
            title="No Active Drop",
            description="There is no unclaimed money drop in this channel right now.",
        )

    if code.strip().upper() != active["code"]:
        return False, build_embed(
            title="Invalid Code",
            description="That code does not match the active drop.",
        )

    claimed = store.pop_active_drop(channel_id)
    if claimed is None:
        return False, build_embed(
            title="Already Claimed",
            description="Someone else claimed this drop first.",
        )

    amount = int(claimed["amount"])
    new_balance = store.add_balance(
        guild_id,
        user.id,
        amount,
        tx_type="grabber_drop",
        note=f"code={claimed['code']}",
    )
    return True, build_embed(
        title="Drop Claimed",
        description=f"{user.mention} grabbed {amount} AC.",
        fields=[
            ("Grabbed", f"{amount}", True),
            ("New Balance", f"{new_balance}", True),
        ],
    )


def build_balance_embed(
    store: GrabberStore,
    guild: discord.Guild,
    user: discord.abc.User,
    prefix: str,
) -> discord.Embed:
    """Build the embed showing a user's grabbed balance and usage info."""
    balance = store.get_balance(guild.id, user.id)
    enabled = store.is_enabled(guild.id)
    return build_embed(
        title=f"Wallet - {user.display_name}",
        description=f"Balance: {balance} AC",
        fields=[
            ("Grabber Status", "Active" if enabled else "Stopped", True),
            ("How to Claim", f"`{prefix}grab <code>` or `/grab <code>`", False),
        ],
        footer=f"Server: {guild.name}",
    )


def build_grab_status_embed(guild: discord.Guild, enabled: bool) -> discord.Embed:
    """Build the embed for grab start/stop/toggle admin actions."""
    state_label = "Started" if enabled else "Stopped"
    detail = (
        "Random money drops are now enabled in active channels."
        if enabled
        else "Random money drops are now disabled."
    )
    return build_embed(
        title=f"Grabber {state_label}",
        description=f"{detail}\nServer: {guild.name}",
    )
