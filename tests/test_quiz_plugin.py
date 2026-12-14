import asyncio
import logging
from types import SimpleNamespace

import discord

from eco.ledger import EcoLedger
from plugins.quiz_plugin import QuizPlugin
from quiz.store import QuizStore


class FakeBot:
    def __init__(self, store, ledger, channel):
        self.quiz_store = store
        self.eco_ledger = ledger
        self.user = SimpleNamespace(id=999)
        self.command_prefix = "!"
        self.engine = SimpleNamespace(config={"command_prefix": "!"})
        self.listeners = {}
        self._channel = channel

    def add_listener(self, cb, name):
        self.listeners.setdefault(name, []).append(cb)

    def remove_listener(self, cb, name):
        if name in self.listeners and cb in self.listeners[name]:
            self.listeners[name].remove(cb)

    def get_channel(self, channel_id):
        return self._channel if channel_id == self._channel.id else None

    def get_guild(self, guild_id):
        return None


class FakeQuizMessage:
    def __init__(self, msg_id):
        self.id = msg_id
        self.embeds = [discord.Embed(title="Quiz #1").set_footer(text="Created by Admin")]
        self.removed = []
        self.edited = []

    async def remove_reaction(self, emoji, user):
        self.removed.append((str(emoji), user.id))

    async def edit(self, *, embed=None):
        self.edited.append(embed)


class FakeChannel:
    def __init__(self, channel_id, message):
        self.id = channel_id
        self.message = message
        self.sent = []

    async def fetch_message(self, msg_id):
        return self.message

    async def send(self, *, embed=None, delete_after=None):
        self.sent.append((embed, delete_after))


def test_quiz_plugin_handles_reactions_vanishes_20s_cleans_up_and_unloads(tmp_path):
    store = QuizStore(str(tmp_path / "quiz.db"))
    ledger = EcoLedger(str(tmp_path / "eco.db"))
    quiz = store.create_quiz(
        1, 10, 99, "Q?", ["OptA", "OptB"], "OptB", 400, reaction_only=True, max_winners=1
    )
    store.set_quiz_message_id(quiz["quiz_id"], 700)

    msg_obj = FakeQuizMessage(700)
    channel = FakeChannel(10, msg_obj)
    bot = FakeBot(store, ledger, channel)
    plugin = QuizPlugin(logger=logging.getLogger("test"), config={})
    plugin.run({"bot": bot})

    assert "on_raw_reaction_add" in bot.listeners
    on_msg = bot.listeners["on_message"][0]
    on_react = bot.listeners["on_raw_reaction_add"][0]

    # Chat typing must be ignored on reaction-only quiz
    asyncio.run(
        on_msg(
            SimpleNamespace(
                author=SimpleNamespace(bot=False, id=5, mention="<@5>"),
                guild=SimpleNamespace(id=1),
                channel=channel,
                content="OptB",
            )
        )
    )
    assert channel.sent == []

    # Bot's own reaction ignored
    asyncio.run(
        on_react(
            SimpleNamespace(
                guild_id=1,
                channel_id=10,
                message_id=700,
                user_id=999,
                member=None,
                emoji=discord.PartialEmoji(name="🇧"),
            )
        )
    )
    assert channel.sent == []

    # Wrong reaction removes reaction silently
    asyncio.run(
        on_react(
            SimpleNamespace(
                guild_id=1,
                channel_id=10,
                message_id=700,
                user_id=20,
                member=SimpleNamespace(id=20, bot=False),
                emoji=discord.PartialEmoji(name="🇦"),
            )
        )
    )
    assert channel.sent == []
    assert msg_obj.removed == [("🇦", 20)]

    # Correct reaction awards AC, sends 20s vanishing embed, edits closed quiz embed
    asyncio.run(
        on_react(
            SimpleNamespace(
                guild_id=1,
                channel_id=10,
                message_id=700,
                user_id=21,
                member=SimpleNamespace(id=21, bot=False, mention="<@21>"),
                emoji=discord.PartialEmoji(name="🇧"),
            )
        )
    )
    assert len(channel.sent) == 1
    assert channel.sent[0][1] == 20.0
    assert ledger.get_account(1, 21)["wallet"] == 400
    assert len(msg_obj.edited) == 1
    assert "Closed" in (msg_obj.edited[0].footer.text or "")

    plugin.on_unload()
    assert bot.listeners["on_message"] == []
    assert bot.listeners["on_raw_reaction_add"] == []
