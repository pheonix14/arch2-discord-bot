import logging
import sqlite3
import types

import discord
import pytest

from eco.ledger import EcoLedger
from grabber.store import GrabberStore
from plugins.pogo_plugin import PogoPlugin
from pogo_link.store import PogoLinkError, PogoStore
from pogo_link.watcher import extract_candidate_pogo_ids, extract_message_text, process_pogo_message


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



def _make_fake_channel(cid: int):
    ch = types.SimpleNamespace(id=cid, sent=[])

    async def _send(**kwargs):
        ch.sent.append(kwargs)
        return types.SimpleNamespace(id=len(ch.sent) + 1)

    ch.send = _send
    return ch


def _make_fake_guild(gid: int, channels=None, members=None):
    ch_map = {c.id: c for c in (channels or [])}

    async def _query_members(**kwargs):
        return []

    return types.SimpleNamespace(
        id=gid,
        name="Test Guild",
        members=members or [],
        get_channel=lambda cid: ch_map.get(cid),
        query_members=_query_members,
    )


@pytest.mark.asyncio
async def test_pogo_mediator_bcl_id_reply_and_learned_name(tmp_path):
    pogo_store = PogoStore(str(tmp_path / "pogo.db"))
    eco = EcoLedger(str(tmp_path / "eco.db"))
    grabber = GrabberStore(str(tmp_path / "grab.db"), eco_ledger=eco)

    pogo_store.set_user_pogo_id(10, 222, "BCL-ADTU-0009")

    ch = _make_fake_channel(700)
    guild = _make_fake_guild(10, channels=[ch])
    bot = types.SimpleNamespace(user=types.SimpleNamespace(id=999), get_user=lambda uid: types.SimpleNamespace(id=uid, mention=f"<@{uid}>"))

    ref_msg = types.SimpleNamespace(
        id=1001,
        author=types.SimpleNamespace(id=222, bot=False, mention="<@222>"),
        content="Project name - WiFi Wave Detector Member : BCL-ADTU-0009 Description : test",
        embeds=[],
    )
    pogo_msg = types.SimpleNamespace(
        id=2001,
        guild=guild,
        channel=ch,
        author=types.SimpleNamespace(id=888, bot=True, name="PogoBot", display_name="PogoBot"),
        content="🎉 Great going, Ranveer Singh Rajpurohit! That's project #5. Build 5 more projects!",
        embeds=[],
        mentions=[],
        reference=types.SimpleNamespace(message_id=1001, resolved=ref_msg),
    )

    embed = await process_pogo_message(bot, pogo_store, grabber, pogo_msg, logging.getLogger("test"))
    assert embed is not None
    assert "<@222>" in embed.description
    assert "BCL-ADTU-0009" in embed.description
    assert eco.get_account(10, 222)["wallet"] == 250
    assert pogo_store.get_user_link(10, 222)["pogo_name"] == "Ranveer Singh Rajpurohit"

    # Follow-up message without reply reference matches via learned pogo_name
    pogo_msg2 = types.SimpleNamespace(
        id=2002,
        guild=guild,
        channel=ch,
        author=types.SimpleNamespace(id=888, bot=True, name="PogoBot", display_name="PogoBot"),
        content="🎉 Great going, Ranveer Singh Rajpurohit! That's project #6.",
        embeds=[],
        mentions=[],
        reference=None,
    )
    embed2 = await process_pogo_message(bot, pogo_store, grabber, pogo_msg2, logging.getLogger("test"))
    assert embed2 is not None
    assert "<@222>" in embed2.description
    assert eco.get_account(10, 222)["wallet"] == 500


@pytest.mark.asyncio
async def test_pogo_mediator_unlinked_bcl_id_prompts_and_does_not_miscredit(tmp_path):
    pogo_store = PogoStore(str(tmp_path / "pogo.db"))
    eco = EcoLedger(str(tmp_path / "eco.db"))
    grabber = GrabberStore(str(tmp_path / "grab.db"), eco_ledger=eco)

    ch = _make_fake_channel(700)
    guild = _make_fake_guild(10, channels=[ch])
    bot = types.SimpleNamespace(user=types.SimpleNamespace(id=999), get_user=lambda uid: None)

    ref_msg = types.SimpleNamespace(
        id=1002,
        author=types.SimpleNamespace(id=333, bot=False, mention="<@333>"),
        content="Here is student build BCL-AOT-0154",
        embeds=[],
    )
    pogo_msg = types.SimpleNamespace(
        id=2003,
        guild=guild,
        channel=ch,
        author=types.SimpleNamespace(id=888, bot=True, name="PogoBot", display_name="PogoBot"),
        content="🎉 Great going, Student Name! That's project #1.",
        embeds=[],
        mentions=[],
        reference=types.SimpleNamespace(message_id=1002, resolved=ref_msg),
    )

    assert "BCL-AOT-0154" in extract_candidate_pogo_ids(ref_msg.content)
    embed = await process_pogo_message(bot, pogo_store, grabber, pogo_msg, logging.getLogger("test"))
    assert eco.get_account(10, 333)["wallet"] == 0
    assert pogo_store.has_message_reward(2003) is False
    assert embed is not None and "pogoidset BCL-AOT-0154" in embed.description


@pytest.mark.asyncio
async def test_pogo_mediator_plain_post_and_embed_parsing_and_plugin_announce_fallback(tmp_path):
    pogo_store = PogoStore(str(tmp_path / "pogo.db"))
    eco = EcoLedger(str(tmp_path / "eco.db"))
    grabber = GrabberStore(str(tmp_path / "grab.db"), eco_ledger=eco)

    pogo_store.set_announce(10, True)
    pogo_store.set_announce_channel(10, 9999)  # Non-existent channel -> fallback to message.channel

    ch = _make_fake_channel(700)
    guild = _make_fake_guild(10, channels=[ch])

    bot = types.SimpleNamespace(
        user=types.SimpleNamespace(id=999),
        pogo_store=pogo_store,
        grabber_store=grabber,
        listeners={},
        add_listener=lambda fn, name: bot.listeners.setdefault(name, []).append(fn),
        remove_listener=lambda fn, name: None,
        get_channel=lambda cid: ch if cid == 700 else None,
        get_user=lambda uid: None,
    )
    plugin = PogoPlugin(logging.getLogger("test"), {"pogo_announce": False})
    plugin.run({"bot": bot})
    on_msg = bot.listeners["on_message"][0]

    ref_msg = types.SimpleNamespace(
        id=1003,
        author=types.SimpleNamespace(id=444, bot=False, mention="<@444>"),
        content="7-Level Water Level Indicator for Water Tank",
        embeds=[],
    )
    emb = discord.Embed(title="Milestone", description="🎉 Great going, Srijan Das! That's project #9.")
    pogo_msg = types.SimpleNamespace(
        id=2004,
        guild=guild,
        channel=ch,
        author=types.SimpleNamespace(id=888, bot=True, name="PogoBot", display_name="PogoBot"),
        content="",
        embeds=[emb],
        mentions=[],
        reference=types.SimpleNamespace(message_id=1003, resolved=ref_msg),
    )

    assert "project #9" in extract_message_text(pogo_msg)
    await on_msg(pogo_msg)
    assert eco.get_account(10, 444)["wallet"] == 250
    assert len(ch.sent) == 1
    assert "<@444>" in ch.sent[0]["embed"].description


@pytest.mark.asyncio
async def test_pogoidset_prefix_command_link_view_conflict_and_clear(tmp_path):
    from commands.pogo.pogoidset import PogoIdSetCommand

    pogo_store = PogoStore(str(tmp_path / "pogo.db"))
    guild = _make_fake_guild(10)
    bot = types.SimpleNamespace(
        pogo_store=pogo_store,
        engine=types.SimpleNamespace(config={"command_prefix": "!"}),
        preference_store=None,
    )

    def _make_ctx(uid: int):
        replies = []

        async def _reply(content=None, **kwargs):
            replies.append((content, kwargs))

        return types.SimpleNamespace(
            guild=guild,
            author=types.SimpleNamespace(id=uid, mention=f"<@{uid}>", display_name=f"U{uid}"),
            reply=_reply,
            replies=replies,
        )

    cmd = PogoIdSetCommand(bot, logging.getLogger("test"), {"command_prefix": "!"})
    ctx1 = _make_ctx(111)
    await cmd.execute(ctx1, "bcl-aot-0154")
    assert "BCL-AOT-0154" in ctx1.replies[-1][1]["embed"].description

    await cmd.execute(ctx1)
    assert "BCL-AOT-0154" in ctx1.replies[-1][1]["embed"].description

    ctx2 = _make_ctx(222)
    await cmd.execute(ctx2, "BCL-AOT-0154")
    assert "already linked" in ctx2.replies[-1][1]["embed"].description.lower()

    await cmd.execute(ctx1, "clear")
    assert pogo_store.get_user_link(10, 111) is None


@pytest.mark.asyncio
async def test_pogo_command_guide_and_setup_view_controls(tmp_path):
    from commands.pogo.pogo import PogoCommand, PogoSetupView

    pogo_store = PogoStore(str(tmp_path / "pogo.db"))
    ch = _make_fake_channel(700)
    pogo_bot_member = types.SimpleNamespace(id=888, bot=True, name="PogoBot", display_name="PogoBot")
    guild = _make_fake_guild(10, channels=[ch], members=[pogo_bot_member])
    bot = types.SimpleNamespace(
        pogo_store=pogo_store,
        engine=types.SimpleNamespace(config={"command_prefix": "!"}),
        preference_store=None,
    )

    def _make_ctx(uid: int, admin: bool):
        replies = []

        async def _reply(content=None, **kwargs):
            replies.append((content, kwargs))

        perms = discord.Permissions(administrator=admin, manage_guild=admin)
        author = types.SimpleNamespace(
            id=uid,
            mention=f"<@{uid}>",
            display_name=f"U{uid}",
            guild_permissions=perms,
        )
        # Make isinstance(..., discord.Member) unnecessary or pass real Member check helper
        return types.SimpleNamespace(
            guild=guild,
            channel=ch,
            author=author,
            message=types.SimpleNamespace(mentions=[], channel_mentions=[]),
            reply=_reply,
            replies=replies,
        )

    cmd = PogoCommand(bot, logging.getLogger("test"), {"command_prefix": "!"})
    assert cmd.hidden is False and cmd.admin_only is False

    # Use monkeypatch-free Member subclass check via mock permissions? Note is_rank_admin checks isinstance(member, discord.Member)
    # Create lightweight test subclass or check non-Member first
    ctx_member = _make_ctx(111, False)
    await cmd.execute(ctx_member)
    assert len(ctx_member.replies) == 1
    assert "pogoidset" in str(ctx_member.replies[0][1]["embed"].fields).lower()
    assert ctx_member.replies[0][1].get("view") is None

    await cmd.execute(ctx_member, "start")
    assert "permission" in ctx_member.replies[-1][1]["embed"].title.lower()

    # Admin context using a real discord.Member-compatible mock
    class FakeAdminMember(discord.Object):
        def __init__(self, uid: int):
            super().__init__(id=uid)
            self.mention = f"<@{uid}>"
            self.display_name = "Admin"
            self.guild_permissions = discord.Permissions(administrator=True, manage_guild=True)

    # Note: is_rank_admin checks isinstance(member, discord.Member), so test PogoSetupView directly
    # and patch isinstance via rankcmd import if needed; even better, test PogoSetupView callbacks directly
    view = PogoSetupView(bot, guild, pogo_store, "!")

    # Check admin toggle buttons mutate store
    class FakeAdminInteraction:
        def __init__(self, uid: int, is_admin: bool):
            self.user = FakeAdminMember(uid) if is_admin else types.SimpleNamespace(id=uid)
            self.edits = []
            self.messages = []
            self.response = self

        async def edit_message(self, **kwargs):
            self.edits.append(kwargs)

        async def send_message(self, *args, **kwargs):
            self.messages.append((args, kwargs))

    # Non-admin users fail interaction_check
    assert await view.interaction_check(FakeAdminInteraction(111, False)) is False

    # Test real-time toggle via view buttons
    inter_admin = FakeAdminInteraction(900, True)
    await view.toggle_enabled.callback(inter_admin)
    assert pogo_store.get_settings(10)["enabled"] is False
    await view.toggle_announce.callback(inter_admin)
    assert pogo_store.get_settings(10)["announce"] is False
    await view.auto_detect_btn.callback(inter_admin)
    assert pogo_store.get_settings(10)["pogo_bot_id"] == 888
