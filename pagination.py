from typing import Any, Dict, Optional

_ACTIVE_PAGINATORS: Dict[int, Any] = {}


def register_paginator(user_id: int, paginator: Any) -> None:
    _ACTIVE_PAGINATORS[user_id] = paginator


def get_paginator(user_id: int) -> Optional[Any]:
    return _ACTIVE_PAGINATORS.get(user_id)
