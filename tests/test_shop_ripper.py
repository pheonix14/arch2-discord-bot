import io
import logging
import random
import types

import pytest
from PIL import Image

from eco.ledger import EcoLedger, EconomyError
from shop.preview import render_shop_preview_png
from shop.secrets import SECRET_HANDLERS
from shop.service import handle_buy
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


class _StubRng(random.Random):
    def __init__(self, roll: float, pct: int = 8):
        super().__init__(0)
        self._roll = roll
        self._pct = pct

    def random(self) -> float:
        return self._roll

    def randint(self, a: int, b: int) -> int:
        assert (a, b) == (5, 10)
        return self._pct


def test_john_the_ripper_requires_ownership_and_preserves_cooldown_on_invalid_targets(tmp_path):
    from shop.john_the_ripper import handle_rip

    store = ShopStore(str(tmp_path / "shop.db"))
    ledger = EcoLedger(str(tmp_path / "eco.db"))
    thief = types.SimpleNamespace(id=10, mention="<@10>", display_name="Thief", bot=False)
    victim = types.SimpleNamespace(id=20, mention="<@20>", display_name="Victim", bot=False)
    bot_user = types.SimpleNamespace(id=30, mention="<@30>", display_name="Bot", bot=True)

    # Without owning secret_1 -> locked embed, no cooldown
    locked = handle_rip(store, ledger, 1, thief, victim, cooldown_seconds=300, rng=_StubRng(0.1))
    assert "john the ripper" in locked.description.lower()
    assert "800" in locked.description

    # Buy John the Ripper for 800 AC
    ledger.credit(1, 10, 800, "test", "seed")
    buy_embed = handle_buy(store, ledger, 1, thief, "John the Ripper", 1)
    assert "purchased" in buy_embed.title.lower() or "john the ripper" in buy_embed.description.lower()
    assert store.get_item_quantity(1, 10, "secret_1") == 1
    assert ledger.get_account(1, 10)["wallet"] == 0

    # Invalid targets do NOT consume cooldown
    self_res = handle_rip(store, ledger, 1, thief, thief, cooldown_seconds=300, rng=_StubRng(0.1))
    assert "yourself" in self_res.description.lower()

    bot_res = handle_rip(store, ledger, 1, thief, bot_user, cooldown_seconds=300, rng=_StubRng(0.1))
    assert "bot" in bot_res.description.lower()

    broke_res = handle_rip(store, ledger, 1, thief, victim, cooldown_seconds=300, rng=_StubRng(0.1))
    assert "0 ac" in broke_res.description.lower()

    # Now fund victim: thief succeeds immediately because invalid targets didn't set cooldown
    ledger.credit(1, 20, 1000, "test", "seed")
    win_res = handle_rip(store, ledger, 1, thief, victim, cooldown_seconds=300, rng=_StubRng(0.1, pct=8))
    assert "80 AC" in win_res.description
    assert ledger.get_account(1, 10)["wallet"] == 80
    assert ledger.get_account(1, 20)["wallet"] == 920


def test_john_the_ripper_failure_roll_cooldown_and_small_wallet(tmp_path):
    from shop.john_the_ripper import handle_rip

    store = ShopStore(str(tmp_path / "shop.db"))
    ledger = EcoLedger(str(tmp_path / "eco.db"))
    thief = types.SimpleNamespace(id=10, mention="<@10>", display_name="Thief", bot=False)
    victim = types.SimpleNamespace(id=20, mention="<@20>", display_name="Victim", bot=False)

    ledger.credit(1, 10, 800, "test", "seed")
    handle_buy(store, ledger, 1, thief, "secret_1", 1)
    ledger.credit(1, 20, 500, "test", "seed")

    # Roll 0.40 -> failure (40% win means < 0.40)
    fail_res = handle_rip(store, ledger, 1, thief, victim, cooldown_seconds=300, rng=_StubRng(0.40))
    assert "failed" in fail_res.title.lower() or "slipped" in fail_res.description.lower()
    assert ledger.get_account(1, 10)["wallet"] == 0
    assert ledger.get_account(1, 20)["wallet"] == 500

    # Immediate retry hits cooldown
    cd_res = handle_rip(store, ledger, 1, thief, victim, cooldown_seconds=300, rng=_StubRng(0.1))
    assert "cooldown" in cd_res.title.lower()

    # Zero-cooldown small wallet (5 AC) steals 1 AC safely
    small_victim = types.SimpleNamespace(id=40, mention="<@40>", display_name="Tiny", bot=False)
    ledger.credit(1, 40, 5, "test", "seed")
    tiny_res = handle_rip(store, ledger, 1, thief, small_victim, cooldown_seconds=0, rng=_StubRng(0.2, pct=5))
    assert "1 AC" in tiny_res.description
    assert ledger.get_account(1, 40)["wallet"] == 4


@pytest.mark.asyncio
async def test_secret_1_handler_and_rip_prefix_command(tmp_path):
    from commands.shop.rip import RipCommand

    store = ShopStore(str(tmp_path / "shop.db"))
    ledger = EcoLedger(str(tmp_path / "eco.db"))
    thief = types.SimpleNamespace(id=10, mention="<@10>", display_name="Thief", bot=False)
    victim = types.SimpleNamespace(id=20, mention="<@20>", display_name="Victim", bot=False)
    ledger.credit(1, 10, 800, "test", "seed")
    handle_buy(store, ledger, 1, thief, "secret_1", 1)
    ledger.credit(1, 20, 1000, "test", "seed")

    handler_res = SECRET_HANDLERS["secret_1"](
        {
            "shop_store": store,
            "eco_ledger": ledger,
            "guild_id": 1,
            "thief": thief,
            "target": victim,
            "cooldown_seconds": 0,
            "rng": _StubRng(0.05, pct=10),
        }
    )
    assert handler_res["status"] == "ok"
    assert ledger.get_account(1, 10)["wallet"] == 100
    assert ledger.get_account(1, 20)["wallet"] == 900

    # Test prefix !rip @username command
    guild = types.SimpleNamespace(
        id=1,
        members=[thief, victim],
        get_member=lambda uid: victim if uid == 20 else (thief if uid == 10 else None),
    )
    bot = types.SimpleNamespace(
        shop_store=store,
        eco_ledger=ledger,
        preference_store=None,
        engine=types.SimpleNamespace(config={"command_prefix": "!", "eco_rip_cooldown_seconds": 0}),
    )
    cmd = RipCommand(bot, logging.getLogger("test"), {"command_prefix": "!", "eco_rip_cooldown_seconds": 0})
    replies = []

    async def _reply(*args, **kwargs):
        replies.append((args, kwargs))

    ctx = types.SimpleNamespace(
        guild=guild,
        author=thief,
        reply=_reply,
    )
    # Missing target shows usage help
    await cmd.execute(ctx)
    assert "rip" in replies[-1][1]["embed"].description.lower()

    # Real target hits handle_rip
    await cmd.execute(ctx, "<@20>")
    assert len(replies) == 2
    assert replies[-1][1]["embed"] is not None
