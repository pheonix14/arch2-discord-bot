import sqlite3

import pytest

from pogo_link.store import PogoLinkError, PogoStore


def test_pogo_store_migrates_existing_db_and_enforces_unique_pogo_id(tmp_path):
    db_file = str(tmp_path / "pogo.db")
    with sqlite3.connect(db_file) as conn:
        conn.executescript(
            """
            CREATE TABLE pogo_settings (
                guild_id INTEGER PRIMARY KEY,
                enabled INTEGER NOT NULL DEFAULT 1,
                reward_amount INTEGER NOT NULL DEFAULT 250,
                pogo_bot_id INTEGER
            );
            INSERT INTO pogo_settings (guild_id, enabled, reward_amount, pogo_bot_id)
            VALUES (10, 1, 300, NULL);
            """
        )

    store = PogoStore(db_file)
    s = store.get_settings(10)
    assert s["reward_amount"] == 300
    assert s["announce"] is True
    assert s["announce_channel_id"] is None

    store.set_announce(10, False)
    store.set_announce_channel(10, 999)
    assert store.get_settings(10)["announce"] is False
    assert store.get_settings(10)["announce_channel_id"] == 999

    link = store.set_user_pogo_id(10, 111, "bcl-aot-0154")
    assert link["pogo_id"] == "BCL-AOT-0154"

    with pytest.raises(PogoLinkError):
        store.set_user_pogo_id(10, 222, "BCL-AOT-0154")

    # Owner can rebind their own ID
    store.set_user_pogo_id(10, 111, "BCL-ADTU-0009", pogo_name="Ranveer Singh Rajpurohit")
    assert store.get_link_by_pogo_id(10, "bcl-aot-0154") is None
    assert store.get_link_by_pogo_name(10, "ranveer singh rajpurohit")["user_id"] == 111
    assert len(store.list_user_links(10)) == 1

    assert store.clear_user_pogo_id(10, 111) is True
    assert store.list_user_links(10) == []
