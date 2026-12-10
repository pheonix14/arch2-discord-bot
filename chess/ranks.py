import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

RANKS_FILE = os.path.join(os.path.dirname(__file__), "..", "storage", "chess_weekly_ranks.json")


def current_week_key() -> str:
    now = datetime.now(timezone.utc)
    iso = now.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def _load_ranks() -> Dict[str, Dict[str, Dict[str, int]]]:
    if not os.path.exists(RANKS_FILE):
        return {}
    try:
        with open(RANKS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_ranks(data: Dict[str, Dict[str, Dict[str, int]]]) -> None:
    os.makedirs(os.path.dirname(RANKS_FILE), exist_ok=True)
    with open(RANKS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def _ensure_player(week_data: Dict[str, Dict[str, int]], user_id: int) -> Dict[str, int]:
    key = str(user_id)
    if key not in week_data:
        week_data[key] = {"wins": 0, "losses": 0, "draws": 0, "points": 0}
    return week_data[key]


def record_chess_result(
    player1_id: int,
    player2_id: int,
    winner_id: Optional[int] = None,
    is_draw: bool = False,
) -> None:
    data = _load_ranks()
    wk = current_week_key()
    week_data = data.setdefault(wk, {})

    p1 = _ensure_player(week_data, player1_id)
    p2 = _ensure_player(week_data, player2_id)

    if is_draw or winner_id is None:
        p1["draws"] += 1
        p1["points"] += 1
        p2["draws"] += 1
        p2["points"] += 1
    elif winner_id == player1_id:
        p1["wins"] += 1
        p1["points"] += 3
        p2["losses"] += 1
    else:
        p2["wins"] += 1
        p2["points"] += 3
        p1["losses"] += 1

    _save_ranks(data)


def get_weekly_leaderboard(limit: int = 10) -> Tuple[str, List[Tuple[int, Dict[str, Any]]]]:
    data = _load_ranks()
    wk = current_week_key()
    week_data = data.get(wk, {})
    entries = [(int(uid), stats) for uid, stats in week_data.items()]
    entries.sort(key=lambda item: (item[1].get("points", 0), item[1].get("wins", 0)), reverse=True)
    return wk, entries[:limit]
