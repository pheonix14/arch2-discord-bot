import logging
import os
import re
from typing import Optional, Tuple

import discord
from discord.ext import commands

from grabber.store import GrabberStore
from helper import build_embed
from pogo_link.store import PogoStore

POGO_PROJECT_RE = re.compile(
    r"Great going,\s*(.+?)!\s*That'?s project #(\d+)\b",
    re.IGNORECASE,
)


def get_pogo_store(bot: commands.Bot) -> PogoStore:
    """Return the shared PogoStore attached to the bot, initializing if needed."""
    store = getattr(bot, "pogo_store", None)
    if store is not None:
        return store

    engine = getattr(bot, "engine", None)
    base_dir = getattr(engine, "base_dir", os.getcwd())
    config = getattr(engine, "config", {})
    rel_db = config.get("pogo_db_path", "data/pogo_link.db")
    default_reward = int(config.get("pogo_reward_amount", 250))
    db_path = os.path.join(base_dir, rel_db)

    store = PogoStore(db_path, default_reward=default_reward)
    bot.pogo_store = store
    return store


def parse_pogo_project_message(content: str) -> Optional[Tuple[str, int]]:
    """Extract (username, project_number) from a PogoBot milestone message."""
    if not content:
        return None
    match = POGO_PROJECT_RE.search(content)
    if not match:
        return None
    name = match.group(1).strip()
    project_num = int(match.group(2))
    return name, project_num


def is_pogo_bot(
    author: discord.abc.User,
    configured_bot_id: Optional[int],
    self_bot_id: Optional[int],
) -> bool:
    """Check whether the message author is PogoBot (and not this bot itself)."""
    if not getattr(author, "bot", False):
        return False
    if self_bot_id is not None and author.id == self_bot_id:
        return False
    if configured_bot_id is not None:
        return author.id == configured_bot_id

    name = getattr(author, "name", "").lower()
    display_name = getattr(author, "display_name", "").lower()
    return "pogo" in name or "pogo" in display_name


async def resolve_target_user(
    message: discord.Message,
    parsed_name: str,
) -> Optional[discord.abc.User]:
    """Resolve the user who triggered PogoBot's reply."""
    if message.reference and message.reference.message_id:
        ref_msg = message.reference.resolved
        if not isinstance(ref_msg, discord.Message):
            try:
                ref_msg = await message.channel.fetch_message(message.reference.message_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                ref_msg = None
        if isinstance(ref_msg, discord.Message) and not ref_msg.author.bot:
            return ref_msg.author

    for mentioned in message.mentions:
        if not mentioned.bot:
            return mentioned

    if message.guild is not None and parsed_name:
        target_lower = parsed_name.lower()
        for member in message.guild.members:
            if member.bot:
                continue
            candidates = {
                member.name.lower(),
                member.display_name.lower(),
                (member.global_name or "").lower(),
            }
            if target_lower in candidates:
                return member

    return None


async def process_pogo_message(
    bot: commands.Bot,
    pogo_store: PogoStore,
    grabber_store: GrabberStore,
    message: discord.Message,
    logger: logging.Logger,
    fallback_bot_id: Optional[int] = None,
) -> Optional[discord.Embed]:
    """Process a PogoBot milestone message and credit the target user if matched."""
    if message.guild is None:
        return None

    settings = pogo_store.get_settings(message.guild.id)
    if not settings["enabled"]:
        return None

    configured_bot_id = settings["pogo_bot_id"] or fallback_bot_id
    self_bot_id = bot.user.id if bot.user else None
    if not is_pogo_bot(message.author, configured_bot_id, self_bot_id):
        return None

    parsed = parse_pogo_project_message(message.content)
    if parsed is None:
        return None

    if pogo_store.has_message_reward(message.id):
        return None

    parsed_name, project_num = parsed
    target_user = await resolve_target_user(message, parsed_name)
    if target_user is None:
        logger.warning(
            "Matched PogoBot project #%s for '%s' in guild %s, but could not resolve user.",
            project_num,
            parsed_name,
            message.guild.id,
        )
        return None

    reward = int(settings["reward_amount"])
    new_balance = grabber_store.add_balance(
        message.guild.id,
        target_user.id,
        reward,
        tx_type="pogo_reward",
        note=f"project #{project_num}",
    )
    pogo_store.record_reward(
        message_id=message.id,
        guild_id=message.guild.id,
        user_id=target_user.id,
        project_number=project_num,
        amount=reward,
    )

    logger.info(
        "Awarded %d AC to user %s for PogoBot project #%d in guild %s.",
        reward,
        target_user.id,
        project_num,
        message.guild.id,
    )
    return build_embed(
        title="Pogo Project Reward",
        description=f"{target_user.mention} received {reward} AC for project #{project_num}.",
        fields=[
            ("Reward", f"{reward}", True),
            ("New Balance", f"{new_balance}", True),
        ],
    )


def build_pogo_status_embed(guild: discord.Guild, settings: dict) -> discord.Embed:
    """Build status/configuration embed for PogoLink."""
    bot_id_text = str(settings["pogo_bot_id"]) if settings["pogo_bot_id"] else "Auto (name contains 'pogo')"
    return build_embed(
        title="Pogo Link Status",
        description=f"Configuration for {guild.name}.",
        fields=[
            ("Status", "Enabled" if settings["enabled"] else "Disabled", True),
            ("Reward Amount", f"{settings['reward_amount']} AC", True),
            ("PogoBot Filter", bot_id_text, False),
        ],
    )
