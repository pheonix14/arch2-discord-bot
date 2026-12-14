import io

import pytest
from PIL import Image

from eco.ledger import EcoLedger, EconomyError
from shop.preview import render_shop_preview_png
from shop.store import ShopStore


def test_shop_has_three_secrets_with_john_the_ripper_at_800(tmp_path):
    store = ShopStore(str(tmp_path / "shop.db"))
    secrets = store.list_items(only_enabled=True, category="secret")
    assert len(secrets) == 3

    item = store.get_item("John the Ripper")
    assert item is not None
    assert item["item_id"] == "secret_1"
    assert item["price"] == 800
    assert item["max_quantity"] == 1

    buf = render_shop_preview_png(item, "")
    img = Image.open(io.BytesIO(buf.getvalue()))
    assert img.size == (720, 220)

    # Confirm secret_2 & secret_3 remain pending reveal with "?" icon box
    s2 = store.get_item("secret_2")
    assert s2 is not None and s2["price"] == 777
    buf2 = render_shop_preview_png(s2, "")
    img2 = Image.open(io.BytesIO(buf2.getvalue()))
    assert img2.size == (720, 220)
    assert buf.getvalue() != buf2.getvalue()


def test_eco_ledger_steal_wallet_percent_atomic(tmp_path):
    ledger = EcoLedger(str(tmp_path / "eco.db"))
    ledger.credit(1, 20, 1000, "test", "seed")
    stolen, thief_acc, victim_acc = ledger.steal_wallet_percent(1, 20, 10, 7, note="rip")
    assert stolen == 70
    assert thief_acc["wallet"] == 70
    assert victim_acc["wallet"] == 930

    # Small wallet (5 AC) still steals at least 1 AC without crashing CHECK(amount > 0)
    ledger.credit(1, 30, 5, "test", "seed")
    stolen_small, _, victim_small = ledger.steal_wallet_percent(1, 30, 10, 5, note="rip")
    assert stolen_small == 1
    assert victim_small["wallet"] == 4

    with pytest.raises(EconomyError):
        ledger.steal_wallet_percent(1, 99, 10, 10, note="empty")

    with pytest.raises(EconomyError):
        ledger.steal_wallet_percent(1, 20, 20, 5, note="self")
