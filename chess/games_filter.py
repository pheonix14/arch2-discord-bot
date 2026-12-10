import json
import os
from typing import Dict, List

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
