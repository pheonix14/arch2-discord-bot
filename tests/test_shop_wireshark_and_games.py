import io
import logging
import types

import pytest
from PIL import Image

from eco.ledger import EcoLedger
from shop.preview import render_shop_preview_png
from shop.service import handle_buy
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


def test_wireshark_requires_ownership_and_scans_10_active_positive_balances_only(tmp_path):
    from shop.wireshark import handle_wireshark

    store = ShopStore(str(tmp_path / "shop.db"))
    ledger = EcoLedger(str(tmp_path / "eco.db"))
    viewer = types.SimpleNamespace(id=10, mention="<@10>", display_name="Scanner", bot=False)
    bot_member = types.SimpleNamespace(id=114, mention="<@114>", display_name="BotUser", bot=True)

    guild = types.SimpleNamespace(
        id=1,
        name="TestGuild",
        get_member=lambda uid: bot_member if uid == 114 else None,
    )

    # Without owning Wireshark -> locked embed, no cooldown
    locked = handle_wireshark(store, ledger, guild, viewer, cooldown_seconds=3600)
    assert "wireshark" in locked.description.lower()
    assert "1300" in locked.description

    # Buy Wireshark for 1300 AC (viewer wallet goes to 0)
    ledger.credit(1, 10, 1300, "test", "seed")
    buy_embed = handle_buy(store, ledger, 1, viewer, "Wireshark", 1)
    assert store.get_item_quantity(1, 10, "tool_wireshark") == 1
    assert "complete" in buy_embed.title.lower()

    # Empty guild (no user has >0 AC) -> does NOT consume cooldown
    empty_res = handle_wireshark(store, ledger, guild, viewer, cooldown_seconds=3600)
    assert "no active" in empty_res.title.lower() or "no active" in empty_res.description.lower()

    # Zero balance user & bot user excluded; 12 positive users -> capped at 10
    ledger.credit(1, 113, 100, "test", "seed")
    ledger.debit(1, 113, 100, "test", "drain")
    ledger.credit(1, 114, 999, "test", "bot_seed")
    for uid in range(101, 113):
        ledger.credit(1, uid, uid * 10, "test", "seed")
        if uid % 2 == 0:
            ledger.deposit(1, uid, uid * 5)

    scan_embed = handle_wireshark(store, ledger, guild, viewer, cooldown_seconds=3600)
    assert "Wireshark" in scan_embed.title
    lines = [line for line in scan_embed.description.splitlines() if line.strip().startswith("#")]
    assert len(lines) == 10
    assert "<@113>" not in scan_embed.description
    assert "<@114>" not in scan_embed.description
    assert "Wallet:" in scan_embed.description and "Total:" in scan_embed.description

    # Cooldown applies (60 minutes)
    cd_embed = handle_wireshark(store, ledger, guild, viewer, cooldown_seconds=3600)
    assert "cooldown" in cd_embed.title.lower()


@pytest.mark.asyncio
async def test_tools_command_lists_john_the_ripper_and_wireshark_and_categories(tmp_path):
    from commands.shop.rip import RipCommand
    from commands.shop.tools import ToolsCommand
    from commands.shop.wireshark import WiresharkCommand

    assert ToolsCommand.category == "Tools"
    assert RipCommand.category == "Tools"
    assert WiresharkCommand.category == "Tools"

    store = ShopStore(str(tmp_path / "shop.db"))
    ledger = EcoLedger(str(tmp_path / "eco.db"))
    user = types.SimpleNamespace(id=10, mention="<@10>", display_name="U10", bot=False)
    ledger.credit(1, 10, 1300, "test", "seed")
    handle_buy(store, ledger, 1, user, "Wireshark", 1)

    bot = types.SimpleNamespace(
        shop_store=store,
        eco_ledger=ledger,
        preference_store=None,
        engine=types.SimpleNamespace(config={"command_prefix": "!", "eco_wireshark_cooldown_seconds": 3600}),
    )
    guild = types.SimpleNamespace(id=1, name="TestGuild", get_member=lambda uid: None)
    replies = []

    async def _reply(*args, **kwargs):
        replies.append((args, kwargs))

    ctx = types.SimpleNamespace(guild=guild, author=user, reply=_reply)
    cmd = ToolsCommand(bot, logging.getLogger("test"), {"command_prefix": "!"})
    await cmd.execute(ctx)
    embed = replies[-1][1]["embed"]
    rendered = f"{embed.title}\n{embed.description}\n{embed.fields}"
    assert "John the Ripper" in rendered
    assert "Wireshark" in rendered
    assert "800 AC" in rendered
    assert "1300 AC" in rendered
    assert "!rip" in rendered
    assert "!wireshark" in rendered


@pytest.mark.asyncio
async def test_games_list_shows_all_fun_and_games_commands_and_filters(tmp_path, monkeypatch):
    import chess.games_filter as gf
    from commands.games.games import GamesCommand

    monkeypatch.setattr(gf, "FILTER_FILE", str(tmp_path / "games_filter.json"))
    guild = types.SimpleNamespace(id=1, name="TestGuild")
    bot = types.SimpleNamespace(preference_store=None, engine=types.SimpleNamespace(config={"command_prefix": "!"}))
    replies = []

    async def _reply(*args, **kwargs):
        replies.append((args, kwargs))

    class FakeAdmin(types.SimpleNamespace):
        pass

    admin = FakeAdmin(id=10, guild_permissions=types.SimpleNamespace(administrator=True, manage_guild=True))
    ctx = types.SimpleNamespace(
        guild=guild,
        channel=types.SimpleNamespace(id=50, mention="<#50>"),
        author=admin,
        message=types.SimpleNamespace(channel_mentions=[]),
        reply=_reply,
    )
    cmd = GamesCommand(bot, logging.getLogger("test"), {"command_prefix": "!"})
    await cmd.execute(ctx, "list")
    embed = replies[-1][1]["embed"]
    full_text = f"{embed.title}\n{embed.description}\n{embed.fields}".lower()
    assert "list of all" in full_text
    for expected in ("flip", "grab", "chess", "cb", "quiz", "work", "daily", "rip", "wireshark", "tools"):
        assert expected in full_text


def test_resolve_message_prefixes_supports_managed_bot_role_mention():
    from helper import is_command_message, resolve_message_prefixes

    other_role = types.SimpleNamespace(id=777, tags=types.SimpleNamespace(bot_id=999))
    bot_role = types.SimpleNamespace(id=555, tags=types.SimpleNamespace(bot_id=1580095632390230108))
    guild = types.SimpleNamespace(id=1, roles=[other_role, bot_role])
    bot = types.SimpleNamespace(
        user=types.SimpleNamespace(id=1580095632390230108),
        preference_store=None,
        engine=types.SimpleNamespace(config={"command_prefix": "!"}),
    )
    msg = types.SimpleNamespace(content="<@&555> help", guild=guild)
    prefixes = resolve_message_prefixes(bot, msg)
    assert "<@&555> " in prefixes
    assert "<@&777> " not in prefixes
    assert is_command_message(bot, msg) is True
