import logging
import os
import re
from typing import Any, Iterable, List, Optional, Tuple

import discord
from discord.ext import commands

from grabber.store import GrabberStore
from helper import build_embed
from pogo_link.store import PogoLinkError, PogoStore

POGO_PROJECT_RE = re.compile(
    r"Great going,\s*(.+?)!\s*That'?s project #(\d+)\b",
    re.IGNORECASE,
)
POGO_MEMBER_LABEL_RE = re.compile(
    r"\b(?:member|pogo(?:\s*id)?|id)\s*[:\-]\s*([A-Za-z0-9][A-Za-z0-9_-]{1,63})",
    re.IGNORECASE,
)
POGO_BCL_ID_RE = re.compile(
    r"\b([A-Za-z]{2,10}-[A-Za-z0-9]{2,16}-\d{1,8})\b",
    re.IGNORECASE,
)


class _LinkedMemberRef:
    """Lightweight user reference when Discord member cache lacks an uncached user."""

    def __init__(self, user_id: int) -> None:
        self.id = int(user_id)
        self.mention = f"<@{self.id}>"
        self.bot = False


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


def extract_message_text(message: Any) -> str:
    """Collect searchable text across message.content and embeds."""
    parts: List[str] = []
    content = getattr(message, "content", None)
    if content:
        parts.append(str(content))
    for embed in getattr(message, "embeds", []) or []:
        if getattr(embed, "title", None):
            parts.append(str(embed.title))
        if getattr(embed, "description", None):
            parts.append(str(embed.description))
        for field in getattr(embed, "fields", []) or []:
            if getattr(field, "name", None):
                parts.append(str(field.name))
            if getattr(field, "value", None):
                parts.append(str(field.value))
        footer = getattr(embed, "footer", None)
        if footer and getattr(footer, "text", None):
            parts.append(str(footer.text))
    return "\n".join(parts)


def extract_candidate_pogo_ids(
    text: str,
    known_ids: Optional[Iterable[str]] = None,
) -> List[str]:
    """Extract candidate Pogo Member IDs (e.g. 'BCL-AOT-0154') from text."""
    if not text:
        return []
    found: List[str] = []
    seen = set()

    def _add(val: str) -> None:
        norm = val.strip().upper()
        if norm and norm not in seen:
            seen.add(norm)
            found.append(norm)

    def _is_probable_pogo_id(val: str) -> bool:
        return bool(POGO_BCL_ID_RE.search(val)) or any(ch.isdigit() for ch in val) or "-" in val or "_" in val

    for match in POGO_MEMBER_LABEL_RE.finditer(text):
        raw_val = match.group(1)
        clean_upper = raw_val.strip().upper()
        if clean_upper in {str(k).strip().upper() for k in (known_ids or ())} or _is_probable_pogo_id(raw_val):
            _add(raw_val)
    for match in POGO_BCL_ID_RE.finditer(text):
        _add(match.group(1))
    for kid in known_ids or ():
        clean = str(kid or "").strip().upper()
        if not clean:
            continue
        pat = rf"(?<![A-Za-z0-9_-]){re.escape(clean)}(?![A-Za-z0-9_-])"
        if re.search(pat, text, re.IGNORECASE):
            _add(clean)

    return found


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


async def _fetch_referenced_message(message: discord.Message) -> Optional[discord.Message]:
    ref = getattr(message, "reference", None)
    if not ref or not getattr(ref, "message_id", None):
        return None
    resolved = getattr(ref, "resolved", None)
    if resolved is not None and hasattr(resolved, "author"):
        return resolved
    channel = getattr(message, "channel", None)
    if channel is None or not hasattr(channel, "fetch_message"):
        return None
    try:
        return await channel.fetch_message(ref.message_id)
    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
        return None


def _resolve_discord_user_ref(bot: Any, guild: Optional[discord.Guild], user_id: int) -> Any:
    if guild is not None and hasattr(guild, "get_member"):
        member = guild.get_member(user_id)
        if member is not None:
            return member
    if bot is not None and hasattr(bot, "get_user"):
        user = bot.get_user(user_id)
        if user is not None:
            return user
    return _LinkedMemberRef(user_id)


async def resolve_target_user(
    message: discord.Message,
    parsed_name: str,
    *,
    pogo_store: Optional[PogoStore] = None,
    bot: Any = None,
) -> Tuple[Optional[Any], Optional[str], Optional[str]]:
    """Mediate Pogo IDs / Pogo names to a Discord user.

    Returns (target_user, matched_pogo_id, unregistered_pogo_id).
    """
    guild = getattr(message, "guild", None)
    ref_msg = await _fetch_referenced_message(message)

    known_ids: List[str] = []
    if pogo_store is not None and guild is not None:
        known_ids = [lk["pogo_id"] for lk in pogo_store.list_user_links(guild.id)]

    ref_text = extract_message_text(ref_msg) if ref_msg is not None else ""
    msg_text = extract_message_text(message)
    candidate_ids = extract_candidate_pogo_ids(ref_text, known_ids)
    for cid in extract_candidate_pogo_ids(msg_text, known_ids):
        if cid not in candidate_ids:
            candidate_ids.append(cid)

    if pogo_store is not None and guild is not None:
        for cid in candidate_ids:
            link = pogo_store.get_link_by_pogo_id(guild.id, cid)
            if link is not None:
                if parsed_name:
                    pogo_store.update_pogo_name(guild.id, link["user_id"], parsed_name)
                return _resolve_discord_user_ref(bot, guild, link["user_id"]), link["pogo_id"], None

        if parsed_name:
            link = pogo_store.get_link_by_pogo_id(guild.id, parsed_name)
            if link is None:
                link = pogo_store.get_link_by_pogo_name(guild.id, parsed_name)
            if link is not None:
                return _resolve_discord_user_ref(bot, guild, link["user_id"]), link["pogo_id"], None

    for mentioned in getattr(message, "mentions", []) or []:
        if not getattr(mentioned, "bot", False):
            return mentioned, None, None

    if candidate_ids:
        return None, None, candidate_ids[0]

    if ref_msg is not None and not getattr(ref_msg.author, "bot", False):
        return ref_msg.author, None, None

    if guild is not None and parsed_name:
        target_lower = parsed_name.lower()
        for member in getattr(guild, "members", []) or []:
            if getattr(member, "bot", False):
                continue
            candidates = {
                str(getattr(member, "name", "")).lower(),
                str(getattr(member, "display_name", "")).lower(),
                str(getattr(member, "global_name", "") or "").lower(),
            }
            if target_lower in candidates:
                return member, None, None

        if hasattr(guild, "query_members"):
            try:
                queried = await guild.query_members(query=parsed_name[:32], limit=5)
                for member in queried:
                    if getattr(member, "bot", False):
                        continue
                    candidates = {
                        str(getattr(member, "name", "")).lower(),
                        str(getattr(member, "display_name", "")).lower(),
                        str(getattr(member, "global_name", "") or "").lower(),
                    }
                    if target_lower in candidates:
                        return member, None, None
            except Exception:
                pass

    return None, None, None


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

    parsed = parse_pogo_project_message(extract_message_text(message))
    if parsed is None:
        return None

    if pogo_store.has_message_reward(message.id):
        return None

    parsed_name, project_num = parsed
    target_user, matched_pogo_id, unregistered_pogo_id = await resolve_target_user(
        message,
        parsed_name,
        pogo_store=pogo_store,
        bot=bot,
    )
    if target_user is None:
        if unregistered_pogo_id:
            logger.info(
                "Detected PogoBot project #%s for unlinked Pogo ID '%s' in guild %s.",
                project_num,
                unregistered_pogo_id,
                message.guild.id,
            )
            return build_embed(
                title="Link Your Pogo ID to Claim Rewards",
                description=(
                    f"Congratulations **{parsed_name}** on project **#{project_num}**!\n"
                    f"Pogo ID `{unregistered_pogo_id}` is not linked to a Discord account yet.\n"
                    f"Run `pogoidset {unregistered_pogo_id}` (or `/pogoidset {unregistered_pogo_id}`) to link your account!"
                ),
            )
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
    id_note = f" (`{matched_pogo_id}`)" if matched_pogo_id else ""
    fields = [
        ("Project", f"#{project_num}", True),
        ("Reward", f"+{reward} AC", True),
        ("New Balance", f"{new_balance} AC", True),
    ]
    if matched_pogo_id:
        fields.append(("Pogo ID", f"`{matched_pogo_id}`", True))
    return build_embed(
        title="Pogo Project Congratulations!",
        description=f"Congratulations {target_user.mention}{id_note}! You received **{reward} AC** for project **#{project_num}**.",
        fields=fields,
    )


def build_pogo_status_embed(guild: discord.Guild, settings: dict) -> discord.Embed:
    """Build status/configuration embed for PogoLink."""
    bot_id_text = (
        f"<@{settings['pogo_bot_id']}> (`{settings['pogo_bot_id']}`)"
        if settings["pogo_bot_id"]
        else "Auto (name contains `pogo`)"
    )
    announce_ch = (
        f"<#{settings['announce_channel_id']}>"
        if settings.get("announce_channel_id")
        else "Same channel as PogoBot"
    )
    return build_embed(
        title="Pogo Link Status",
        description=f"Configuration for {guild.name}.",
        fields=[
            ("Status", "Enabled" if settings["enabled"] else "Disabled", True),
            ("Reward Amount", f"{settings['reward_amount']} AC", True),
            ("Announcements", "On" if settings.get("announce", True) else "Off", True),
            ("Congrats Channel", announce_ch, True),
            ("PogoBot Filter", bot_id_text, False),
        ],
    )


def build_pogo_guide_embed(
    guild: discord.Guild,
    settings: dict,
    prefix: str,
    *,
    user_link: Optional[dict] = None,
    link_count: int = 0,
    is_admin: bool = False,
) -> discord.Embed:
    """Build the real-time PogoBot setup guide embed for members and admins."""
    bot_id_text = (
        f"<@{settings['pogo_bot_id']}> (`{settings['pogo_bot_id']}`)"
        if settings["pogo_bot_id"]
        else "Auto (bot name contains `pogo`)"
    )
    announce_ch = (
        f"<#{settings['announce_channel_id']}>"
        if settings.get("announce_channel_id")
        else "Same channel where PogoBot replies"
    )
    my_link = (
        f"`{user_link['pogo_id']}`"
        + (f" ({user_link['pogo_name']})" if user_link.get("pogo_name") else "")
        if user_link
        else f"Not linked yet — run `{prefix}pogoidset <your_pogo_id>`"
    )

    member_steps = (
        f"1. Link your Pogo ID once: `{prefix}pogoidset BCL-AOT-0154` (or `/pogoidset`)\n"
        f"2. Post your project in chat with your Pogo ID (e.g. `Member : BCL-AOT-0154`).\n"
        f"3. When **PogoBot** congratulates your project, Archy matches your Pogo ID to your Discord UID and rewards **{settings['reward_amount']} AC** automatically!"
    )
    fields = [
        ("Status", "Enabled" if settings["enabled"] else "Disabled", True),
        ("Reward", f"{settings['reward_amount']} AC", True),
        ("Announcements", "On" if settings.get("announce", True) else "Off", True),
        ("Congrats Channel", announce_ch, True),
        ("PogoBot Target", bot_id_text, True),
        ("Linked Members", str(link_count), True),
        ("Your Pogo ID", my_link, False),
        ("Member Guide (How Linking Works)", member_steps, False),
    ]
    if is_admin:
        admin_steps = (
            "Use the buttons & channel menu below for instant setup, or commands:\n"
            f"• `{prefix}pogo start` / `stop` — toggle reward watching\n"
            f"• `{prefix}pogo announce on|off` — toggle congratulations\n"
            f"• `{prefix}pogo channel #channel|same` — set congrats channel\n"
            f"• `{prefix}pogo reward <amount>` — set AC reward\n"
            f"• `{prefix}pogo bot <bot_id|auto>` — lock PogoBot ID\n"
            f"• `{prefix}pogo link @user <id>` / `unlink <@user|id>` / `links`"
        )
        fields.append(("Admin Real-Time Setup", admin_steps, False))

    return build_embed(
        title="PogoBot Congratulations & Mediator Setup",
        description=(
            f"Archy bridges **PogoBot's Pogo IDs** (`BCL-...`) to **Discord UIDs** in {guild.name}."
        ),
        fields=fields,
    )


def handle_pogoidset(
    store: PogoStore,
    guild: discord.Guild,
    user: discord.abc.User,
    prefix: str,
    raw_id: Optional[str] = None,
    raw_name: Optional[str] = None,
    *,
    clear: bool = False,
) -> discord.Embed:
    """Handle linking, viewing, or clearing a user's Pogo Member ID."""
    if clear or (raw_id and raw_id.strip().lower() in ("clear", "unlink", "remove")):
        removed = store.clear_user_pogo_id(guild.id, user.id)
        if removed:
            return build_embed(
                "Pogo ID Unlinked",
                f"{user.mention}, your Pogo ID link in {guild.name} has been removed.",
            )
        return build_embed(
            "No Pogo ID Linked",
            f"You do not have a linked Pogo ID yet. Use `{prefix}pogoidset <your_pogo_id>` to link one.",
        )

    if not raw_id or not raw_id.strip():
        link = store.get_user_link(guild.id, user.id)
        if link is None:
            return build_embed(
                "Pogo ID Not Linked",
                (
                    f"You haven't linked your Pogo ID yet.\n"
                    f"Run `{prefix}pogoidset <your_pogo_id>` (for example `{prefix}pogoidset BCL-AOT-0154`)."
                ),
            )
        name_line = f"\n**Pogo Name:** {link['pogo_name']}" if link.get("pogo_name") else ""
        return build_embed(
            "Your Linked Pogo ID",
            f"{user.mention} is linked to `{link['pogo_id']}`{name_line}.\n"
            f"Run `{prefix}pogoidset <new_id>` to update or `{prefix}pogoidset clear` to unlink.",
        )

    try:
        link = store.set_user_pogo_id(guild.id, user.id, raw_id, pogo_name=raw_name)
    except PogoLinkError as exc:
        return build_embed("Could Not Link Pogo ID", str(exc))

    fields = [("Pogo ID", f"`{link['pogo_id']}`", True)]
    if link.get("pogo_name"):
        fields.append(("Pogo Name", link["pogo_name"], True))
    return build_embed(
        "Pogo ID Linked!",
        f"{user.mention} is now mediated to Pogo ID `{link['pogo_id']}` in {guild.name}.",
        fields=fields,
    )
