import asyncio
from types import SimpleNamespace

import discord

from eco.ledger import EcoLedger
from quiz.service import (
    OPTION_EMOJIS,
    handle_quiz_guess,
    handle_quiz_reaction,
    publish_quiz_to_channel,
    validate_quiz_inputs,
)
from quiz.store import QuizStore


class FakeMessage:
    def __init__(self, msg_id=101, fail_on=None):
        self.id = msg_id
        self.reactions = []
        self.deleted = False
        self.fail_on = fail_on

    async def add_reaction(self, emoji):
        if self.fail_on == emoji:
            raise discord.HTTPException(
                SimpleNamespace(status=403, reason="Forbidden"),
                "Missing Add Reactions",
            )
        self.reactions.append(emoji)

    async def delete(self):
        self.deleted = True


class FakeChannel:
    def __init__(self, channel_id=10, fail_reaction_on=None):
        self.id = channel_id
        self.sent = []
        self.fail_reaction_on = fail_reaction_on

    async def send(self, *, embed=None, **kwargs):
        msg = FakeMessage(msg_id=500 + len(self.sent), fail_on=self.fail_reaction_on)
        self.sent.append((embed, msg))
        return msg


def test_validate_quiz_inputs_rejects_one_option_and_mismatched_answer():
    ok, _, err = validate_quiz_inputs("Q?", "A", ["Only one"])
    assert ok is False
    assert err is not None and "at least 2" in (err.description or "")

    ok2, _, err2 = validate_quiz_inputs("Q?", "Z", ["Red", "Blue"])
    assert ok2 is False
    assert err2 is not None and "match one of the options" in (err2.description or "")


def test_publish_reaction_quiz_adds_emojis_and_rolls_back_on_reaction_error(tmp_path):
    store = QuizStore(str(tmp_path / "quiz.db"))
    bot = SimpleNamespace(
        quiz_store=store,
        engine=SimpleNamespace(config={"quiz_reward_min": 300, "quiz_reward_max": 300}),
    )
    guild = SimpleNamespace(id=1)
    creator = SimpleNamespace(id=99, display_name="Admin")

    bad_channel = FakeChannel(10, fail_reaction_on=OPTION_EMOJIS[1])
    ok, quiz, msg, err = asyncio.run(
        publish_quiz_to_channel(
            bot, guild, bad_channel, creator, "Color?", "B", ["Red", "Blue"], max_winners=2
        )
    )
    assert ok is False
    assert quiz is None and msg is None
    assert "reaction" in (err.description or "").lower()
    assert store.get_active_quiz(10) is None
    assert bad_channel.sent[0][1].deleted is True

    good_channel = FakeChannel(10)
    ok2, quiz2, msg2, _ = asyncio.run(
        publish_quiz_to_channel(
            bot, guild, good_channel, creator, "Color?", "B", ["Red", "Blue"], max_winners=2
        )
    )
    assert ok2 is True
    assert quiz2 is not None and msg2 is not None
    assert msg2.reactions == ["🇦", "🇧"]
    assert quiz2["message_id"] == msg2.id
    assert quiz2["reaction_only"] is True
    assert quiz2["max_winners"] == 2


def test_handle_quiz_reaction_ignores_unrelated_hides_answer_until_close_and_blocks_typing(
    tmp_path,
):
    store = QuizStore(str(tmp_path / "quiz.db"))
    ledger = EcoLedger(str(tmp_path / "eco.db"))
    quiz = store.create_quiz(
        1,
        10,
        99,
        "Color?",
        ["Red", "Blue"],
        "Blue",
        350,
        reaction_only=True,
        max_winners=2,
    )
    store.set_quiz_message_id(quiz["quiz_id"], 777)

    typed = handle_quiz_guess(
        store,
        ledger,
        1,
        10,
        SimpleNamespace(id=5, mention="<@5>"),
        "Blue",
        via_message=False,
    )
    assert typed is not None and "reaction-only" in (typed.description or "").lower()
    assert (
        handle_quiz_guess(
            store,
            ledger,
            1,
            10,
            SimpleNamespace(id=5, mention="<@5>"),
            "Blue",
            via_message=True,
        )
        is None
    )

    ignored = handle_quiz_reaction(store, ledger, 1, 777, 5, "<@5>", "😂")
    assert ignored is not None and ignored["status"] == "ignored_emoji"

    win1 = handle_quiz_reaction(store, ledger, 1, 777, 5, "<@5>", "🇧")
    assert win1 is not None
    assert win1["status"] == "correct"
    assert win1["delete_after"] == 20.0
    assert win1["closed"] is False
    assert "Blue" not in (win1["embed"].description or "")
    assert ledger.get_account(1, 5)["wallet"] == 350

    dup = handle_quiz_reaction(store, ledger, 1, 777, 5, "<@5>", "🇦")
    assert dup is not None
    assert dup["status"] == "already_attempted"
    assert dup["remove_reaction"] is True

    win2 = handle_quiz_reaction(store, ledger, 1, 777, 6, "<@6>", "🇧")
    assert win2 is not None
    assert win2["status"] == "correct"
    assert win2["delete_after"] == 20.0
    assert win2["closed"] is True
    assert "Blue" in (win2["embed"].description or "")
    assert ledger.get_account(1, 6)["wallet"] == 350
