import json
import os
from typing import Any, Dict, List

from helper import build_embed

AVAILABLE_GAMES = ["chess", "quiz", "all"]
FILTER_FILE = os.path.join(os.path.dirname(__file__), "..", "storage", "games_filter.json")


def _load_filters() -> Dict[str, Dict[str, List[int]]]:
    if not os.path.exists(FILTER_FILE):
        return {}
    try:
        with open(FILTER_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_filters(data: Dict[str, Dict[str, List[int]]]) -> None:
    os.makedirs(os.path.dirname(FILTER_FILE), exist_ok=True)
    with open(FILTER_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def add_channel_filter(guild_id: int, game_name: str, channel_id: int) -> None:
    game = game_name.lower()
    data = _load_filters()
    g_key = str(guild_id)
    guild_filters = data.setdefault(g_key, {})
    channels = guild_filters.setdefault(game, [])
    if channel_id not in channels:
        channels.append(channel_id)
    _save_filters(data)


def remove_channel_filter(guild_id: int, game_name: str, channel_id: int) -> bool:
    game = game_name.lower()
    data = _load_filters()
    g_key = str(guild_id)
    guild_filters = data.get(g_key, {})
    channels = guild_filters.get(game, [])
    if channel_id in channels:
        channels.remove(channel_id)
        if not channels:
            guild_filters.pop(game, None)
        _save_filters(data)
        return True
    return False


def get_guild_filters(guild_id: int) -> Dict[str, List[int]]:
    data = _load_filters()
    return data.get(str(guild_id), {})


def is_channel_allowed(guild_id: int | None, game_name: str, channel_id: int | None) -> bool:
    if guild_id is None or channel_id is None:
        return True
    guild_filters = get_guild_filters(guild_id)
    game_channels = guild_filters.get(game_name.lower(), [])
    all_channels = guild_filters.get("all", [])

    if not game_channels and not all_channels:
        return True
    allowed = set(game_channels) | set(all_channels)
    return channel_id in allowed


def build_games_list_embed(guild_id: int | None, prefix: str = "!") -> Any:
    """Build the full Fun & Games command directory plus server channel filters."""
    fields = [
        (
            "Board & Strategy Games",
            (
                f"• `{prefix}chess @user [time]` / `{prefix}cb @user [time]` — Challenge someone to DM chess\n"
                f"• `{prefix}chess solo [easy|medium|hard] [time]` — Play Chess vs AI\n"
                f"• `{prefix}chess rank` — Weekly chess leaderboard\n"
                f"• `{prefix}quiz answer <guess>` — Answer server quizzes for **300–500 AC**"
            ),
            False,
        ),
        (
            "Economy Minigames & Drops",
            (
                f"• `{prefix}flip <heads|tails>` (`cf`, `coinflip`) — Flip a coin for **200–600 AC**\n"
                f"• `{prefix}grab [code]` (`g`) — Claim chat money drops or check your wallet\n"
                f"• `{prefix}work` / `{prefix}daily` — Earn ArchCoins on cooldown\n"
                f"• `{prefix}pay @user <amount>` / `{prefix}balance` / `{prefix}rich` — Send AC & view top balances"
            ),
            False,
        ),
        (
            "Shop & Special Tools",
            (
                f"• `{prefix}shop` / `{prefix}tools` / `{prefix}inventory` — Browse cosmetics & unlockable tools\n"
                f"• `{prefix}rip @user` (`jtr`) — *John the Ripper* (`800 AC`): 40% chance to steal 5–10% wallet AC\n"
                f"• `{prefix}wireshark` (`ws`) — *Wireshark* (`1300 AC`): Scan 10 active users' Wallet + Total AC"
            ),
            False,
        ),
    ]

    filter_lines: List[str] = []
    if guild_id is not None:
        filters = get_guild_filters(guild_id)
        if filters:
            for game_name, ch_ids in filters.items():
                ch_mentions = ", ".join(f"<#{cid}>" for cid in ch_ids)
                filter_lines.append(f"• `{game_name}`: {ch_mentions}")
        else:
            filter_lines.append("All channels allowed (no channel filter set).")
    else:
        filter_lines.append("Run in a server to view channel filters.")
    filter_lines.append(
        f"Admins: `{prefix}games filter <{'|'.join(AVAILABLE_GAMES)}> [#channel]`"
    )
    fields.append(("Channel Filters", "\n".join(filter_lines), False))

    return build_embed(
        title="Fun & Games Commands",
        description="This is a list of all the fun and games commands you can use and run:",
        fields=fields,
    )
