import base64
import difflib
import importlib.util
import inspect
import math
import os
import re
import sqlite3
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple, Type

import discord
from discord.ext import commands


def discover_python_files(root_dir: str) -> List[Tuple[str, str]]:
    """Recursively find .py files under root_dir, returning (module_key, path)."""
    os.makedirs(root_dir, exist_ok=True)
    discovered: List[Tuple[str, str]] = []

    for current_root, dirs, files in os.walk(root_dir):
        dirs[:] = sorted(d for d in dirs if not d.startswith("_") and d != "__pycache__")
        for filename in sorted(files):
            if not filename.endswith(".py") or filename.startswith("_"):
                continue
            full_path = os.path.join(current_root, filename)
            rel_path = os.path.relpath(full_path, root_dir)
            module_key = rel_path[:-3].replace(os.sep, ".")
            discovered.append((module_key, full_path))

    return discovered


def load_subclasses_from_file(
    file_path: str,
    module_prefix: str,
    module_key: str,
    base_class: Type[Any],
    logger: Any,
) -> List[Type[Any]]:
    """Import a module file and return all concrete subclasses of base_class."""
    full_module_name = f"{module_prefix}.{module_key}"
    spec = importlib.util.spec_from_file_location(full_module_name, file_path)
    if spec is None or spec.loader is None:
        logger.warning("Could not create module spec for %s", file_path)
        return []

    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        logger.error("Failed to import %s: %s", full_module_name, exc)
        return []

    classes: List[Type[Any]] = []
    for _, obj in inspect.getmembers(module, inspect.isclass):
        if (
            issubclass(obj, base_class)
            and obj is not base_class
            and not inspect.isabstract(obj)
        ):
            classes.append(obj)
    return classes


def format_uptime(start_time: float) -> str:
    """Format elapsed seconds since start_time into a readable duration string."""
    elapsed = max(0, int(time.time() - start_time))
    days, rem = divmod(elapsed, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)

    parts: List[str] = []
    if days:
        parts.append(f"{days}d")
    if hours or parts:
        parts.append(f"{hours}h")
    if minutes or parts:
        parts.append(f"{minutes}m")
    parts.append(f"{seconds}s")
    return " ".join(parts)


def get_latency_ms(bot: commands.Bot) -> Optional[int]:
    """Return rounded gateway latency in milliseconds, or None if unavailable."""
    if bot.latency is None or math.isnan(bot.latency):
        return None
    return round(bot.latency * 1000)


def build_embed(
    title: str,
    description: str = "",
    color: int | discord.Color = 0x2B2D31,
    fields: Optional[List[Tuple[str, str, bool]]] = None,
    footer: Optional[str] = None,
) -> discord.Embed:
    """Create a standardized Discord embed without emojis."""
    embed = discord.Embed(title=title, description=description, color=color)
    if fields:
        for name, value, inline in fields:
            embed.add_field(name=name, value=value, inline=inline)
    embed.set_footer(text=footer if footer else "Developed by pheonix14")
    return embed


def build_ping_embed(bot: commands.Bot, start_time: float) -> discord.Embed:
    """Build the embed for the ping command."""
    latency_ms = get_latency_ms(bot)
    latency_text = f"{latency_ms} ms" if latency_ms is not None else "N/A"
    uptime = format_uptime(start_time)
    return build_embed(
        title="Pong",
        description="Bot connection metrics.",
        fields=[
            ("Gateway Latency", latency_text, True),
            ("Uptime", uptime, True),
        ],
        footer="Status: Online",
    )


def build_start_embed(bot: commands.Bot, prefix: str) -> discord.Embed:
    """Build the embed for the start command."""
    bot_name = bot.user.name if bot.user else "Archy"
    return build_embed(
        title=f"{bot_name} Ready",
        description=(
            f"{bot_name} is active and running.\n"
            f"Use `{prefix}help` or `/help` to view available commands."
        ),
        fields=[
            ("Prefix", f"`{prefix}`", True),
            ("Slash Commands", "Enabled", True),
            ("Quick Check", f"`{prefix}ping` or `/ping`", False),
        ],
    )


def extract_user_id(token: str) -> Optional[int]:
    """Parse a Discord user ID from a mention (<@id>/<@!id>) or numeric string."""
    clean = token.strip()
    match = re.match(r"^<@!?(\d+)>$", clean) or re.match(r"^(\d+)$", clean)
    return int(match.group(1)) if match else None


def resolve_member(guild: discord.Guild, token: str) -> Optional[discord.Member]:
    """Resolve a guild member from a mention, numeric ID, or username."""
    uid = extract_user_id(token)
    if uid is not None:
        return guild.get_member(uid)
    return guild.get_member_named(token)


async def resolve_member_or_fetch(
    guild: discord.Guild,
    token: str,
    *,
    mentions: Sequence[Any] = (),
    bot_id: Optional[int] = None,
) -> Optional[discord.abc.User]:
    """Resolve a cached guild member, falling back to non-bot mentions or guild.fetch_member."""
    member = resolve_member(guild, token)
    if member is not None:
        return member
    uid = extract_user_id(token)
    for m in mentions or ():
        mid = getattr(m, "id", None)
        if mid is None or (bot_id is not None and mid == bot_id):
            continue
        if uid is None or mid == uid:
            return m
    if uid is not None and hasattr(guild, "fetch_member"):
        try:
            return await guild.fetch_member(uid)
        except Exception:
            return None
    return None


def get_minimal_permissions() -> discord.Permissions:
    """Return the minimal Discord permissions required for basic bot operation."""
    return discord.Permissions(
        view_channel=True,
        send_messages=True,
        send_messages_in_threads=True,
        manage_messages=True,
        embed_links=True,
        attach_files=True,
        read_message_history=True,
        add_reactions=True,
        use_external_emojis=True,
    )


def get_client_id(bot: commands.Bot) -> Optional[int]:
    """Resolve the bot application/client ID from the running bot or token."""
    if bot.application_id:
        return bot.application_id
    if bot.user:
        return bot.user.id
    token = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    if "." in token:
        encoded_id = token.split(".", 1)[0]
        padding = "=" * (-len(encoded_id) % 4)
        try:
            return int(base64.b64decode(encoded_id + padding).decode("utf-8"))
        except Exception:
            return None
    return None


def build_invite_url(bot: commands.Bot) -> Optional[str]:
    """Build an OAuth2 invite URL with minimal required permissions."""
    client_id = get_client_id(bot)
    if client_id is None:
        return None
    return discord.utils.oauth_url(
        client_id,
        permissions=get_minimal_permissions(),
        scopes=("bot", "applications.commands"),
    )


def build_invite_embed(bot: commands.Bot) -> discord.Embed:
    """Build the embed for the invite command."""
    url = build_invite_url(bot)
    if not url:
        return build_embed(
            title="Invite Unavailable",
            description="Could not resolve the bot client ID.",
        )

    bot_name = bot.user.name if bot.user else "Archy"
    return build_embed(
        title=f"Invite {bot_name}",
        description=f"[Click here to invite {bot_name}]({url}) [•](https://github.com/pheonix14/arch2-discord-bot)",
        fields=[
            (
                "Requested Permissions",
                "View Channels, Send Messages, Send Messages in Threads, Manage Messages, Embed Links, Attach Files, Read Message History, Add Reactions, Use External Emojis",
                False,
            ),
            ("Invite URL", url, False),
        ],
    )


class PreferenceStore:
    """SQLite store for per-command user mute and DM delivery preferences."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS command_preferences (
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    command_name TEXT NOT NULL,
                    muted INTEGER NOT NULL DEFAULT 0,
                    dm_enabled INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id, command_name)
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS guild_prefixes (
                    guild_id INTEGER PRIMARY KEY,
                    prefix TEXT NOT NULL
                );
                """
            )

    def get_guild_prefix(self, guild_id: Optional[int], default_prefix: str = "!") -> str:
        if guild_id is None:
            return default_prefix
        with self._connect() as conn:
            row = conn.execute(
                "SELECT prefix FROM guild_prefixes WHERE guild_id = ?",
                (guild_id,),
            ).fetchone()
        return row["prefix"] if row else default_prefix

    def set_guild_prefix(self, guild_id: int, prefix: str) -> str:
        clean = prefix.strip()
        if not clean or len(clean) > 5 or " " in clean:
            raise ValueError("Prefix must be 1 to 5 characters with no spaces.")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO guild_prefixes (guild_id, prefix)
                VALUES (?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET prefix = excluded.prefix
                """,
                (guild_id, clean),
            )
        return clean

    def reset_guild_prefix(self, guild_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM guild_prefixes WHERE guild_id = ?", (guild_id,))

    def get_prefs(self, guild_id: int, user_id: int, command_name: str) -> Dict[str, bool]:
        key = command_name.strip().lower()
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT muted, dm_enabled FROM command_preferences
                WHERE guild_id = ? AND user_id = ? AND command_name = ?
                """,
                (guild_id, user_id, key),
            ).fetchone()
        if not row:
            return {"muted": False, "dm_enabled": False}
        return {"muted": bool(row["muted"]), "dm_enabled": bool(row["dm_enabled"])}

    def set_muted(self, guild_id: int, user_id: int, command_name: str, muted: bool) -> bool:
        key = command_name.strip().lower()
        current = self.get_prefs(guild_id, user_id, key)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO command_preferences (guild_id, user_id, command_name, muted, dm_enabled)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(guild_id, user_id, command_name)
                DO UPDATE SET muted = excluded.muted
                """,
                (guild_id, user_id, key, 1 if muted else 0, 1 if current["dm_enabled"] else 0),
            )
        return muted

    def toggle_dm(self, guild_id: int, user_id: int, command_name: str) -> bool:
        key = command_name.strip().lower()
        current = self.get_prefs(guild_id, user_id, key)
        new_dm = not current["dm_enabled"]
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO command_preferences (guild_id, user_id, command_name, muted, dm_enabled)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(guild_id, user_id, command_name)
                DO UPDATE SET dm_enabled = excluded.dm_enabled
                """,
                (guild_id, user_id, key, 1 if current["muted"] else 0, 1 if new_dm else 0),
            )
        return new_dm


def get_preference_store(bot: commands.Bot) -> PreferenceStore:
    """Return the shared PreferenceStore attached to the bot."""
    store = getattr(bot, "preference_store", None)
    if store is not None:
        return store

    engine = getattr(bot, "engine", None)
    base_dir = getattr(engine, "base_dir", os.getcwd())
    config = getattr(engine, "config", {})
    rel_db = config.get("preferences_db_path", "data/preferences.db")
    store = PreferenceStore(os.path.join(base_dir, rel_db))
    bot.preference_store = store
    return store


async def deliver_embed(
    bot: commands.Bot,
    ctx: commands.Context,
    command_name: str,
    allow_dm: bool,
    embed: discord.Embed,
) -> None:
    """Send a command embed to DM if enabled for allow_dm commands, else reply in channel."""
    if allow_dm and ctx.guild is not None:
        prefs = get_preference_store(bot).get_prefs(ctx.guild.id, ctx.author.id, command_name)
        if prefs["dm_enabled"]:
            try:
                await ctx.author.send(embed=embed)
                await ctx.reply("Sent to your DMs.", mention_author=False)
                return
            except discord.Forbidden:
                await ctx.reply(
                    "Could not send DM. Please enable DMs from server members. Showing here instead:",
                    embed=embed,
                    mention_author=False,
                )
                return
    await ctx.reply(embed=embed, mention_author=False)


def get_active_prefix(bot: commands.Bot, guild_id: Optional[int]) -> str:
    """Return the configured custom prefix for a guild, or default from config."""
    engine = getattr(bot, "engine", None)
    config = getattr(engine, "config", {})
    default_prefix = config.get("command_prefix", "!")
    return get_preference_store(bot).get_guild_prefix(guild_id, default_prefix)


def resolve_message_prefixes(bot: commands.Bot, message: discord.Message) -> List[str]:
    """Return all valid prefixes for a message: @mention, managed @role, 'archy ', and custom prefix."""
    guild_id = message.guild.id if message.guild else None
    custom = get_active_prefix(bot, guild_id)
    prefixes = list(commands.when_mentioned(bot, message))
    bot_user = getattr(bot, "user", None)
    if message.guild is not None and bot_user is not None:
        for role in getattr(message.guild, "roles", ()) or ():
            tags = getattr(role, "tags", None)
            if tags is not None and getattr(tags, "bot_id", None) == bot_user.id:
                prefixes.append(f"<@&{role.id}> ")
                break
    prefixes.append(custom)
    if message.content.lower().startswith("archy "):
        prefixes.append(message.content[:6])
    return prefixes


def is_command_message(bot: commands.Bot, message: discord.Message) -> bool:
    """Return True if message begins with any active bot prefix."""
    return any(message.content.startswith(p) for p in resolve_message_prefixes(bot, message))


def suggest_command(
    command_manager: Any,
    attempted: str,
    is_admin: bool = False,
) -> Optional[str]:
    """Return the closest visible command name for an unrecognized command."""
    clean = attempted.strip().lower()
    if not clean:
        return None

    cmds: Dict[str, Any] = getattr(command_manager, "commands", {})
    alias_to_name: Dict[str, str] = {}
    for cmd in cmds.values():
        if getattr(cmd, "hidden", False):
            continue
        if getattr(cmd, "admin_only", False) and not is_admin:
            continue
        alias_to_name[cmd.name.lower()] = cmd.name
        for alias in getattr(cmd, "aliases", []):
            alias_to_name[alias.lower()] = cmd.name

    matches = difflib.get_close_matches(clean, list(alias_to_name.keys()), n=1, cutoff=0.55)
    if not matches:
        return None
    return alias_to_name[matches[0]]


HELP_RED = 0xED4245


def is_guild_admin(member: discord.abc.User) -> bool:
    """Return True if the user has Manage Server or Administrator permission."""
    if not isinstance(member, discord.Member):
        return False
    perms = member.guild_permissions
    return perms.administrator or perms.manage_guild


def _append_chunked_fields(
    fields: List[Tuple[str, str, bool]],
    title: str,
    lines: List[str],
    max_len: int = 1000,
) -> None:
    """Append lines across one or more embed fields, keeping each <= max_len chars."""
    if not lines:
        fields.append((title, "None loaded", False))
        return

    chunks: List[str] = []
    current: List[str] = []
    current_len = 0

    for line in lines:
        line_len = len(line) + (1 if current else 0)
        if current and current_len + line_len > max_len:
            chunks.append("\n".join(current))
            current = [line]
            current_len = len(line)
        else:
            current.append(line)
            current_len += line_len

    if current:
        chunks.append("\n".join(current))

    for idx, chunk in enumerate(chunks):
        label = title if idx == 0 else f"{title} ({idx + 1})"
        fields.append((label, chunk, False))


def build_help_embed(
    bot: commands.Bot,
    prefix: str,
    command_manager: Any,
    slash_manager: Any,
    query: Optional[str] = None,
    is_admin: bool = False,
) -> discord.Embed:
    """Build the embed for normal commands (hiding hidden and admin-only entries)."""
    prefix_cmds: Dict[str, Any] = getattr(command_manager, "commands", {})
    slash_cmds: Dict[str, Any] = getattr(slash_manager, "commands", {})

    if query:
        key = query.strip().lower().lstrip("/").lstrip("-")
        if key.startswith(prefix.lower()):
            key = key[len(prefix):]

        p_cmd = prefix_cmds.get(key)
        if p_cmd is None:
            for candidate in prefix_cmds.values():
                if key in [a.lower() for a in getattr(candidate, "aliases", [])]:
                    p_cmd = candidate
                    break

        resolved_name = p_cmd.name if p_cmd else key
        s_cmd = slash_cmds.get(resolved_name) or slash_cmds.get(key)
        if p_cmd and (
            getattr(p_cmd, "hidden", False)
            or (getattr(p_cmd, "admin_only", False) and not is_admin)
        ):
            p_cmd = None
        if s_cmd and (
            getattr(s_cmd, "hidden", False)
            or (getattr(s_cmd, "admin_only", False) and not is_admin)
        ):
            s_cmd = None
        if not p_cmd and not s_cmd:
            return build_embed(
                title="Command Not Found",
                description=f"No command named `{key}` was found.",
                color=HELP_RED,
            )

        fields: List[Tuple[str, str, bool]] = []
        if p_cmd:
            aliases = ", ".join(f"`{prefix}{a}`" for a in p_cmd.aliases) or "None"
            fields.append(("Prefix Usage", f"`{prefix}{p_cmd.usage}`", False))
            fields.append(("Aliases", aliases, True))
        if s_cmd:
            fields.append(("Slash Usage", f"`/{s_cmd.name}`", False))

        description = (p_cmd.description if p_cmd else s_cmd.description) or "No description."
        category = (p_cmd.category if p_cmd else s_cmd.category) or "General"
        fields.append(("Category", category, True))

        return build_embed(
            title=f"Command: {resolved_name}",
            description=description,
            color=HELP_RED,
            fields=fields,
        )

    pages = build_help_pages(bot, prefix, command_manager, slash_manager)
    return pages[0]


def build_help_pages(
    bot: commands.Bot,
    prefix: str,
    command_manager: Any,
    slash_manager: Any,
) -> List[discord.Embed]:
    """Build red paginated help embeds grouped by category."""
    prefix_cmds: Dict[str, Any] = getattr(command_manager, "commands", {})
    slash_cmds: Dict[str, Any] = getattr(slash_manager, "commands", {})

    def _norm_category(raw: str) -> str:
        cat = (raw or "Core").strip()
        if cat in ("Utility", "General"):
            return "Core"
        return cat

    buckets: Dict[str, Dict[str, List[str]]] = {}
    for cmd in sorted(prefix_cmds.values(), key=lambda c: c.name):
        if getattr(cmd, "hidden", False) or getattr(cmd, "admin_only", False):
            continue
        cat = _norm_category(getattr(cmd, "category", "Core"))
        buckets.setdefault(cat, {"prefix": [], "slash": []})
        buckets[cat]["prefix"].append(f"`{prefix}{cmd.name}` - {cmd.description}")

    for cmd in sorted(slash_cmds.values(), key=lambda c: c.name):
        if getattr(cmd, "hidden", False) or getattr(cmd, "admin_only", False):
            continue
        cat = _norm_category(getattr(cmd, "category", "Core"))
        buckets.setdefault(cat, {"prefix": [], "slash": []})
        buckets[cat]["slash"].append(f"`/{cmd.name}` - {cmd.description}")

    order = ["Core", "Economy", "Shop", "Tools", "Games", "Chess", "Profile", "Rank", "Grabber", "Quiz", "Pogo Link"]
    ordered_cats = [c for c in order if c in buckets] + [
        c for c in sorted(buckets.keys()) if c not in order
    ]

    bot_name = bot.user.name if bot.user else "Archy"
    if not ordered_cats:
        return [
            build_embed(
                title=f"{bot_name} Help",
                description="No commands loaded.",
                color=HELP_RED,
                footer="Page 1 of 1",
            )
        ]

    total = len(ordered_cats)
    pages: List[discord.Embed] = []
    for idx, cat in enumerate(ordered_cats, start=1):
        fields: List[Tuple[str, str, bool]] = []
        if buckets[cat]["prefix"]:
            _append_chunked_fields(fields, "Prefix Commands", buckets[cat]["prefix"])
        if buckets[cat]["slash"]:
            _append_chunked_fields(fields, "Slash Commands", buckets[cat]["slash"])

        pages.append(
            build_embed(
                title=f"{bot_name} Help - {cat}",
                description=(
                    f"Use `{prefix}<command>`, `archy <command>`, or mention `{bot_name}`.\n"
                    f"Use `{prefix}help <command>` or `/help <command>` for details."
                ),
                color=HELP_RED,
                fields=fields,
                footer=f"Page {idx} of {total} | Use < and > to change pages",
            )
        )
    return pages


class HelpView(discord.ui.View):
    """Interactive red paginated help view with left (<) and right (>) arrow buttons."""

    def __init__(self, pages: List[discord.Embed], user_id: int):
        super().__init__(timeout=120.0)
        self.pages = pages
        self.user_id = user_id
        self.index = 0
        many = len(pages) > 1
        self.prev_btn.disabled = not many
        self.next_btn.disabled = not many

    def current_embed(self) -> discord.Embed:
        return self.pages[self.index]

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "Run `help` yourself to browse pages.",
                ephemeral=True,
            )
            return False
        return True

    async def on_timeout(self) -> None:
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True

    async def on_error(
        self,
        interaction: discord.Interaction,
        error: Exception,
        item: discord.ui.Item[Any],
    ) -> None:
        if not interaction.response.is_done():
            await interaction.response.send_message(
                f"Help action failed: {error}",
                ephemeral=True,
            )

    @discord.ui.button(label="<", style=discord.ButtonStyle.secondary)
    async def prev_btn(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        self.index = (self.index - 1) % len(self.pages)
        await interaction.response.edit_message(embed=self.current_embed(), view=self)

    @discord.ui.button(label=">", style=discord.ButtonStyle.secondary)
    async def next_btn(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        self.index = (self.index + 1) % len(self.pages)
        await interaction.response.edit_message(embed=self.current_embed(), view=self)


def build_admin_help_embed(
    bot: commands.Bot,
    prefix: str,
    command_manager: Any,
    slash_manager: Any,
) -> discord.Embed:
    """Build the admin-only commands embed delivered to admins via DM."""
    prefix_cmds: Dict[str, Any] = getattr(command_manager, "commands", {})
    slash_cmds: Dict[str, Any] = getattr(slash_manager, "commands", {})

    admin_prefix = [
        f"`{prefix}{cmd.name}` - {cmd.description}"
        for cmd in sorted(prefix_cmds.values(), key=lambda c: c.name)
        if getattr(cmd, "admin_only", False) and not getattr(cmd, "hidden", False)
    ]
    admin_slash = [
        f"`/{cmd.name}` - {cmd.description}"
        for cmd in sorted(slash_cmds.values(), key=lambda c: c.name)
        if getattr(cmd, "admin_only", False) and not getattr(cmd, "hidden", False)
    ]
    admin_subcommands = [
        f"`{prefix}rank start | stop | channel #ch1 #ch2 | channel off`",
        f"`{prefix}grab start | stop | toggle`",
        f"`{prefix}quiz create <question> | [options] | <answer>` / `/quiz create`",
        f"`{prefix}quiz close` / `/quiz close`",
        f"`{prefix}quizbutton` / `/quizbutton`",
        f"`{prefix}prefix <new_prefix | reset>` / `/prefix`",
    ]

    admin_fields: List[Tuple[str, str, bool]] = []
    _append_chunked_fields(admin_fields, "Admin Prefix Commands", admin_prefix)
    _append_chunked_fields(admin_fields, "Admin Slash Commands", admin_slash)
    _append_chunked_fields(admin_fields, "Admin Subcommands", admin_subcommands)

    bot_name = bot.user.name if bot.user else "Archy"
    return build_embed(
        title=f"{bot_name} Admin Commands",
        description="Server administration commands (Manage Server / Administrator).",
        color=HELP_RED,
        fields=admin_fields,
    )
