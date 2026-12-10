import os
import random
from typing import Dict, Optional

import discord
from discord.ext import commands

from eco.ledger import EcoLedger, EconomyError
from helper import build_embed


def get_eco_ledger(bot: commands.Bot) -> EcoLedger:
    """Return the shared EcoLedger attached to the bot, initializing if needed."""
    ledger = getattr(bot, "eco_ledger", None)
    if ledger is not None:
        return ledger

    engine = getattr(bot, "engine", None)
    base_dir = getattr(engine, "base_dir", os.getcwd())
    config = getattr(engine, "config", {})
    rel_db = config.get("eco_db_path", "data/economy.db")
    db_path = os.path.join(base_dir, rel_db)

    ledger = EcoLedger(db_path)
    bot.eco_ledger = ledger
    return ledger


def format_duration(seconds: int) -> str:
    hours, rem = divmod(max(0, seconds), 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if hours:
        parts.append(f"{hours}h")
    if minutes or parts:
        parts.append(f"{minutes}m")
    parts.append(f"{secs}s")
    return " ".join(parts)


def parse_amount_token(token: str) -> Optional[int]:
    """Parse a positive integer or 'all' (returns None for 'all')."""
    clean = token.strip().lower()
    if clean == "all":
        return None
    if not clean.isdigit():
        raise EconomyError("Amount must be a positive whole number or `all`.")
    val = int(clean)
    if val <= 0:
        raise EconomyError("Amount must be greater than zero.")
    return val


def build_balance_embed(
    ledger: EcoLedger,
    guild: discord.Guild,
    target: discord.abc.User,
) -> discord.Embed:
    acc = ledger.get_account(guild.id, target.id)
    return build_embed(
        title=f"Economy Account - {target.display_name}",
        fields=[
            ("Wallet", f"{acc['wallet']} AC", True),
            ("Bank", f"{acc['bank']} AC", True),
            ("Total", f"{acc['total']} AC", True),
        ],
        footer=f"Server: {guild.name}",
    )


def handle_daily(
    ledger: EcoLedger,
    guild_id: int,
    user: discord.abc.User,
    config: Dict,
) -> discord.Embed:
    amount = int(config.get("eco_daily_amount", 200))
    cooldown = int(config.get("eco_daily_cooldown_seconds", 86400))
    ok, retry_after, acc = ledger.claim_cooldown_reward(
        guild_id=guild_id,
        user_id=user.id,
        action="daily",
        cooldown_seconds=cooldown,
        amount=amount,
        note="daily_reward",
    )
    if not ok:
        return build_embed(
            title="Daily Cooldown",
            description=f"You already claimed your daily reward. Try again in {format_duration(retry_after)}.",
        )
    return build_embed(
        title="Daily Claimed",
        description=f"{user.mention} received {amount} AC.",
        fields=[
            ("Wallet", f"{acc['wallet']} AC", True),
            ("Total", f"{acc['total']} AC", True),
        ],
    )


def handle_work(
    ledger: EcoLedger,
    guild_id: int,
    user: discord.abc.User,
    config: Dict,
) -> discord.Embed:
    work_min = int(config.get("eco_work_min", 40))
    work_max = int(config.get("eco_work_max", 120))
    cooldown = int(config.get("eco_work_cooldown_seconds", 3600))
    amount = random.randint(work_min, work_max)

    ok, retry_after, acc = ledger.claim_cooldown_reward(
        guild_id=guild_id,
        user_id=user.id,
        action="work",
        cooldown_seconds=cooldown,
        amount=amount,
        note="work_reward",
    )
    if not ok:
        return build_embed(
            title="Work Cooldown",
            description=f"You can work again in {format_duration(retry_after)}.",
        )
    return build_embed(
        title="Work Complete",
        description=f"{user.mention} earned {amount} AC.",
        fields=[
            ("Wallet", f"{acc['wallet']} AC", True),
            ("Total", f"{acc['total']} AC", True),
        ],
    )


def handle_pay(
    ledger: EcoLedger,
    guild_id: int,
    sender: discord.abc.User,
    receiver: discord.abc.User,
    amount: int,
) -> discord.Embed:
    if receiver.bot:
        return build_embed(
            title="Transfer Blocked",
            description="You cannot send ArchCoins to a bot account.",
        )
    try:
        sender_acc, receiver_acc = ledger.transfer(
            guild_id=guild_id,
            from_user_id=sender.id,
            to_user_id=receiver.id,
            amount=amount,
        )
    except EconomyError as exc:
        return build_embed(title="Transfer Failed", description=str(exc))

    return build_embed(
        title="Transfer Complete",
        description=f"{sender.mention} sent {amount} AC to {receiver.mention}.",
        fields=[
            (f"{sender.display_name} Wallet", f"{sender_acc['wallet']} AC", True),
            (f"{receiver.display_name} Wallet", f"{receiver_acc['wallet']} AC", True),
        ],
    )


def handle_deposit(
    ledger: EcoLedger,
    guild_id: int,
    user: discord.abc.User,
    amount: Optional[int],
) -> discord.Embed:
    try:
        moved, acc = ledger.deposit(guild_id, user.id, amount)
    except EconomyError as exc:
        return build_embed(title="Deposit Failed", description=str(exc))
    return build_embed(
        title="Deposit Complete",
        description=f"Deposited {moved} AC into your bank.",
        fields=[
            ("Wallet", f"{acc['wallet']} AC", True),
            ("Bank", f"{acc['bank']} AC", True),
        ],
    )


def handle_withdraw(
    ledger: EcoLedger,
    guild_id: int,
    user: discord.abc.User,
    amount: Optional[int],
) -> discord.Embed:
    try:
        moved, acc = ledger.withdraw(guild_id, user.id, amount)
    except EconomyError as exc:
        return build_embed(title="Withdraw Failed", description=str(exc))
    return build_embed(
        title="Withdrawal Complete",
        description=f"Withdrew {moved} AC to your wallet.",
        fields=[
            ("Wallet", f"{acc['wallet']} AC", True),
            ("Bank", f"{acc['bank']} AC", True),
        ],
    )


def build_rich_embed(
    ledger: EcoLedger,
    guild: discord.Guild,
    limit: int = 10,
) -> discord.Embed:
    rows = ledger.get_leaderboard(guild.id, limit=limit)
    if not rows:
        return build_embed(
            title="Economy Leaderboard",
            description="No balances recorded in this server yet.",
        )
    lines = [
        f"#{idx} - <@{uid}> : {total} AC (Wallet: {wallet} | Bank: {bank})"
        for idx, (uid, total, wallet, bank) in enumerate(rows, start=1)
    ]
    return build_embed(
        title="Economy Leaderboard",
        description="\n".join(lines),
        footer=f"Server: {guild.name}",
    )


def normalize_coin_side(choice: str) -> Optional[str]:
    clean = choice.strip().lower()
    if clean in ("h", "head", "heads"):
        return "heads"
    if clean in ("t", "tail", "tails"):
        return "tails"
    return None


def handle_flip(
    ledger: EcoLedger,
    guild_id: int,
    user: discord.abc.User,
    choice: str,
    config: Dict,
) -> discord.Embed:
    side = normalize_coin_side(choice)
    if side is None:
        return build_embed(
            title="Invalid Choice",
            description="Choose `heads` or `tails`.",
        )

    cooldown = int(
        config.get("minigame_cooldown_seconds", config.get("eco_flip_cooldown_seconds", 30))
    )
    ok, retry_after = ledger.check_and_set_cooldown(guild_id, user.id, "minigame", cooldown)
    if not ok:
        return build_embed(
            title="Minigame Cooldown",
            description=f"Wait {format_duration(retry_after)} before playing another minigame.",
        )

    outcome = random.choice(["heads", "tails"])
    if outcome == side:
        flip_min = int(config.get("eco_flip_min", 200))
        flip_max = int(config.get("eco_flip_max", 600))
        reward = random.randint(flip_min, flip_max)
        acc = ledger.credit(
            guild_id=guild_id,
            user_id=user.id,
            amount=reward,
            tx_type="coinflip",
            note=f"choice={side};outcome={outcome}",
        )
        return build_embed(
            title="Coin Flip - Win",
            description=f"The coin landed on **{outcome}**. {user.mention} won {reward} AC.",
            fields=[
                ("Choice", side.title(), True),
                ("Reward", f"{reward} AC", True),
                ("Wallet", f"{acc['wallet']} AC", True),
            ],
        )

    return build_embed(
        title="Coin Flip - Loss",
        description=f"The coin landed on **{outcome}**. {user.mention} chose {side} and won 0 AC.",
        fields=[
            ("Choice", side.title(), True),
            ("Result", outcome.title(), True),
        ],
    )
