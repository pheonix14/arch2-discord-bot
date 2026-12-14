import io
import types

import pytest
from PIL import Image

from eco.ledger import EcoLedger
from shop.preview import render_shop_preview_png
from shop.store import ShopStore
from shop.view import ShopView


def test_shop_has_wireshark_in_tools_category_at_1300_and_keeps_three_secrets(tmp_path):
    store = ShopStore(str(tmp_path / "shop.db"))
    secrets = store.list_items(only_enabled=True, category="secret")
    assert len(secrets) == 3

    tools = store.list_items(only_enabled=True, category="tools")
    assert len(tools) == 1
    ws = store.get_item("Wireshark")
    assert ws is not None
    assert ws["item_id"] == "tool_wireshark"
    assert ws["price"] == 1300
    assert ws["category"] == "tools"
    assert ws["max_quantity"] == 1

    buf = render_shop_preview_png(ws, "")
    img = Image.open(io.BytesIO(buf.getvalue()))
    assert img.size == (720, 220)

    s2 = store.get_item("secret_2")
    assert s2 is not None
    buf2 = render_shop_preview_png(s2, "")
    assert buf.getvalue() != buf2.getvalue()


@pytest.mark.asyncio
async def test_shop_view_has_tools_tab_button(tmp_path):
    store = ShopStore(str(tmp_path / "shop.db"))
    ledger = EcoLedger(str(tmp_path / "eco.db"))
    bot = types.SimpleNamespace(
        shop_store=store,
        eco_ledger=ledger,
        engine=types.SimpleNamespace(base_dir=str(tmp_path), config={"command_prefix": "!"}),
    )
    guild = types.SimpleNamespace(id=1, name="TestGuild")
    view = ShopView(bot=bot, guild=guild, user_id=10, prefix="!", category="tools")
    assert hasattr(view, "cat_tools_btn")
    assert view.cat_tools_btn.label == "Tools"
    assert len(view.items) == 1
    assert view.items[0]["item_id"] == "tool_wireshark"


def test_eco_ledger_get_active_balances_orders_recent_and_filters_positive(tmp_path):
    ledger = EcoLedger(str(tmp_path / "eco.db"))
    # User 1 ends at 0 total -> excluded
    ledger.credit(1, 1, 100, "test", "seed")
    ledger.debit(1, 1, 100, "test", "drain")
    # Users 2, 3, 4 have positive balances in increasing recency
    ledger.credit(1, 2, 150, "test", "seed")
    ledger.credit(1, 3, 500, "test", "seed")
    ledger.deposit(1, 3, 500)
    ledger.credit(1, 4, 50, "test", "seed")

    rows = ledger.get_active_balances(1, limit=10, min_total=1)
    user_ids = [r[0] for r in rows]
    assert 1 not in user_ids
    assert set(user_ids) == {2, 3, 4}
    # User 4 was updated most recently, user 2 oldest among active
    assert user_ids[0] == 4
    assert user_ids[-1] == 2
