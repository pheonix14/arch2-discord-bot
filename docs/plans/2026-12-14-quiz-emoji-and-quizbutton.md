# Quiz Emoji Reactions & QuizButton Implementation Plan

> For the executing agent: use godmode:inline-execution or godmode:delegated-execution
> to run this plan task by task. Steps use checkboxes for tracking.

**Goal:** Add emoji-reaction answering (`🇦`–`🇩`) with admin-chosen winner modes (`1 Winner`, `Multiple`, or `Count = N`), 20-second vanishing congratulation embeds, single-attempt-per-user locks, and an interactive `!quizbutton` / `/quizbutton` admin panel to Archy 2's quiz system.
**Design:** Approved in conversation on 2026-12-14 (small change; design summary and specification recorded in conversation).
**Architecture:** Extend `QuizStore` (`data/quiz.db`) with idempotent `PRAGMA table_info` column migrations (`message_id`, `reaction_only`, `max_winners`, `winner_count`), extract reusable validation, publishing, and reaction evaluation helpers into `quiz/service.py`, place Discord UI views/modals in `quiz/view.py`, attach `on_raw_reaction_add` alongside `on_message` in `plugins/quiz_plugin.py`, update `!quiz` / `/quiz`, and add `!quizbutton` / `/quizbutton`.
**Stack:** Python 3.13.14, `discord.py` 2.7.1, `sqlite3`, `pytest` 9.1.1.

## Global Constraints
- Runtime: Python `3.13.14`, `discord.py==2.7.1`, `sqlite3` (no new third-party dependencies).
- Intents & Permissions: `Engine` enables `discord.Intents.default()` (`reactions == True`) and `message_content = True`, while `members` is `False`; never assume `guild.members` or `payload.member` is cached.
- Discord Modal limits: `discord.ui.Modal` accepts at most 5 child items (`ValueError` above 5); use at most 3 `TextInput` fields in `QuizCreateModal` and 1 in `WinnerCountModal`.
- Hot-reload safety: `QuizPlugin` (`plugins/quiz_plugin.py`) must remove both `on_message` and `on_raw_reaction_add` listeners on reload/unload, and `quiz` is purged via `reloader.purge_feature_modules()`.
- Existing no-option free-text quizzes (`options == []`) retain typing-based single-winner behavior; 2–4 option quizzes are reaction-only.

## Review Focus
1. Unrelated emoji reaction on an active quiz message (e.g., 😂 instead of `🇦`–`🇩`): ignored without consuming the user's single attempt (pinned to Task 2 & Task 3).
2. Duplicate reaction / un-react then re-react / simultaneous last-slot race: SQLite `BEGIN IMMEDIATE` + `quiz_attempts(quiz_id, user_id)` blocks repeat attempts and prevents exceeding `max_winners` (pinned to Task 1).
3. Spoiling the answer in `multiple` / `count` modes: typing via chat, `!quiz answer`, or `/quiz answer` is blocked without spending an attempt, and congratulation embeds omit `correct_answer` until the quiz closes (pinned to Task 1, Task 2, Task 3 & Task 5).
4. Missing `Add Reactions` or `Manage Messages` permissions: failed initial `add_reaction` closes/rolls back the quiz so no unanswerable quiz remains active; failed `remove_reaction` degrades silently without breaking rewards (pinned to Task 2 & Task 3).
5. Invalid or unauthorized setup inputs (`Specific Count` <= 0 or non-numeric, non-admin button clicks, invalid modal option counts): non-admins are rejected ephemerally, invalid counts never create a quiz, and 1 option or >4 options are rejected cleanly (pinned to Task 4 & Task 6).

## Sources
- Local codebase inspection (2026-12-14): `quiz/store.py`, `quiz/service.py`, `plugins/quiz_plugin.py`, `commands/quiz/quiz.py`, `slash_commands/quiz/quiz.py`, `profile/store.py` (lines 43–58 `PRAGMA table_info` + `ALTER TABLE` pattern), `shop/view.py`, `chess/service.py` (lines 599–645 `ChallengeView`), `slash_commands/eco/eco_admin.py` (lines 11–40 `admin_only` + `default_permissions`), `engine.py` (lines 40–48 intents, line 158 `delete_after`).
- Local `discord.py` `2.7.1` inspection (2026-12-14): `discord.Intents.default().reactions == True`, `discord.RawReactionActionEvent`, `discord.abc.Messageable.send(..., delete_after=...)`, `discord.Message.add_reaction`, `discord.Message.remove_reaction`, `discord.PartialEmoji(name='🇦')`, `discord.ui.Modal.add_item` (5-child cap), `discord.InteractionResponse.send_modal`.

## File Map
| File | Action | Responsibility |
|---|---|---|
| `quiz/store.py` | Modify | Migrate `quizzes` schema, manage `message_id`, `max_winners`, `winner_count`, `reaction_only`, and atomic `submit_answer` / `submit_reaction_answer` |
| `quiz/service.py` | Modify | Input validation, reaction-quiz embed & publishing with rollback, `handle_quiz_guess` guard, `handle_quiz_reaction` & 20s congrats embed |
| `quiz/view.py` | Create | `WinnerCountModal`, `QuizWinnerModeView`, `QuizCreateModal`, `QuizButtonPanelView`, `build_quizbutton_panel_embed` |
| `plugins/quiz_plugin.py` | Modify | Ignore chat guesses on `reaction_only` quizzes; attach/unload `on_raw_reaction_add` for 20s congrats + best-effort reaction cleanup |
| `commands/quiz/quiz.py` | Modify | Prompt winner mode via `QuizWinnerModeView` for 2–4 option `!quiz create`; show 10s redirect notice on `reaction_only` `!quiz answer` |
| `slash_commands/quiz/quiz.py` | Modify | Prompt winner mode via ephemeral `QuizWinnerModeView` for 2–4 option `/quiz create`; show ephemeral notice on `reaction_only` `/quiz answer` |
| `commands/quiz/quizbutton.py` | Create | Admin-only `!quizbutton` prefix command opening `QuizButtonPanelView` |
| `slash_commands/quiz/quizbutton.py` | Create | Admin-only `/quizbutton` slash command opening ephemeral `QuizButtonPanelView` |
| `helper.py` | Modify | Document `!quizbutton` / `/quizbutton` in `build_admin_help_embed` |
| `tests/test_quiz_store.py` | Create | Unit tests for `QuizStore` migrations, winner modes, concurrency, and single-attempt locking |
| `tests/test_quiz_service.py` | Create | Unit tests for validation, publishing rollback, reaction handling, and congratulation visibility |
| `tests/test_quiz_plugin.py` | Create | Async unit tests for `QuizPlugin` `on_message` and `on_raw_reaction_add` |
| `tests/test_quiz_views.py` | Create | Async unit tests for `QuizWinnerModeView`, `WinnerCountModal`, `QuizCreateModal`, and `QuizButtonPanelView` |
| `tests/test_quiz_commands.py` | Create | Async unit tests for `!quiz` and `/quiz` create/answer wiring |
| `tests/test_quizbutton_commands.py` | Create | Async unit tests for `!quizbutton`, `/quizbutton`, and `build_admin_help_embed` |

---

### Task 1: `QuizStore` Migration, Winner Modes & Reaction Submission

**Files:**
- Modify: `quiz/store.py:21-211`
- Test: `tests/test_quiz_store.py`

**Covers:** Single-attempt locking, `1 Winner` / `Multiple` / `Count = N` winner limits, `message_id` lookup, `reaction_only` typing lock, and existing DB migration.

**Interfaces:**
- Produces in `quiz/store.py`:
  - `QuizStore.create_quiz(self, guild_id: int, channel_id: int, creator_id: int, question: str, options: List[str], correct_answer: str, reward_amount: int, reaction_only: bool = False, max_winners: Optional[int] = 1, message_id: Optional[int] = None) -> Dict[str, Any]`
  - `QuizStore.set_quiz_message_id(self, quiz_id: int, message_id: int) -> None`
  - `QuizStore.close_quiz_by_id(self, quiz_id: int) -> bool`
  - `QuizStore.get_active_reaction_quiz(self, message_id: int) -> Optional[Dict[str, Any]]`
  - `QuizStore.submit_answer(self, channel_id: int, user_id: int, guess: str) -> Tuple[str, Optional[Dict[str, Any]]]` (returns `"reaction_only"` without recording attempt when `reaction_only` is True)
  - `QuizStore.submit_reaction_answer(self, message_id: int, user_id: int, guess: str) -> Tuple[str, Optional[Dict[str, Any]]]`
  - Consumed by Task 2, Task 3, Task 4, Task 5, Task 6.

- [ ] **Step 1: Write the failing tests**

```python
import sqlite3
from quiz.store import QuizStore


def test_migrates_legacy_quizzes_table(tmp_path):
    db_path = tmp_path / "legacy_quiz.db"
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE quizzes (
                quiz_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                creator_id INTEGER NOT NULL,
                question TEXT NOT NULL,
                options_json TEXT NOT NULL DEFAULT '[]',
                correct_answer TEXT NOT NULL,
                reward_amount INTEGER NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                winner_id INTEGER,
                created_at REAL NOT NULL
            );
            CREATE TABLE quiz_attempts (
                quiz_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                answered_at REAL NOT NULL,
                PRIMARY KEY (quiz_id, user_id)
            );
            INSERT INTO quizzes (guild_id, channel_id, creator_id, question, options_json, correct_answer, reward_amount, active, created_at)
            VALUES (1, 10, 99, 'Old?', '["A","B"]', 'A', 350, 1, 1.0);
            """
        )

    store = QuizStore(str(db_path))
    quiz = store.get_active_quiz(10)
    assert quiz is not None
    assert quiz["message_id"] is None
    assert quiz["reaction_only"] is False
    assert quiz["max_winners"] == 1
    assert quiz["winner_count"] == 0


def test_reaction_quiz_blocks_typed_submit_without_spending_attempt(tmp_path):
    store = QuizStore(str(tmp_path / "quiz.db"))
    quiz = store.create_quiz(
        guild_id=1,
        channel_id=10,
        creator_id=99,
        question="2+2?",
        options=["3", "4"],
        correct_answer="4",
        reward_amount=400,
        reaction_only=True,
        max_winners=1,
    )
    store.set_quiz_message_id(quiz["quiz_id"], 555)

    status, _ = store.submit_answer(10, 1001, "4")
    assert status == "reaction_only"

    r_status, r_quiz = store.submit_reaction_answer(555, 1001, "B")
    assert r_status == "correct"
    assert r_quiz["active"] is False
    assert r_quiz["winner_count"] == 1


def test_reaction_quiz_count_limit_and_single_attempt_per_user(tmp_path):
    store = QuizStore(str(tmp_path / "quiz.db"))
    quiz = store.create_quiz(
        guild_id=1,
        channel_id=10,
        creator_id=99,
        question="Sky color?",
        options=["Green", "Blue"],
        correct_answer="Blue",
        reward_amount=300,
        reaction_only=True,
        max_winners=2,
    )
    store.set_quiz_message_id(quiz["quiz_id"], 777)

    assert store.submit_reaction_answer(777, 1, "A")[0] == "wrong"
    assert store.submit_reaction_answer(777, 1, "B")[0] == "already_attempted"

    st2, q2 = store.submit_reaction_answer(777, 2, "B")
    assert st2 == "correct"
    assert q2["active"] is True
    assert q2["winner_count"] == 1

    assert store.submit_reaction_answer(777, 2, "B")[0] == "already_attempted"

    st3, q3 = store.submit_reaction_answer(777, 3, "B")
    assert st3 == "correct"
    assert q3["active"] is False
    assert q3["winner_count"] == 2

    assert store.submit_reaction_answer(777, 4, "B")[0] == "no_quiz"


def test_reaction_quiz_unlimited_multiple_winners_stay_open(tmp_path):
    store = QuizStore(str(tmp_path / "quiz.db"))
    quiz = store.create_quiz(
        guild_id=1,
        channel_id=10,
        creator_id=99,
        question="Pick A",
        options=["Yes", "No"],
        correct_answer="Yes",
        reward_amount=350,
        reaction_only=True,
        max_winners=None,
    )
    store.set_quiz_message_id(quiz["quiz_id"], 888)

    for uid in (11, 12, 13):
        st, q = store.submit_reaction_answer(888, uid, "A")
        assert st == "correct"
        assert q["active"] is True

    assert store.get_active_reaction_quiz(888)["winner_count"] == 3
    assert store.close_quiz_by_id(quiz["quiz_id"]) is True
    assert store.get_active_reaction_quiz(888) is None
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `pytest tests/test_quiz_store.py`
Expected: FAIL with `TypeError: QuizStore.create_quiz() got an unexpected keyword argument 'reaction_only'` and missing methods `set_quiz_message_id` / `submit_reaction_answer`.

- [ ] **Step 3: Update `quiz/store.py:21-211`**

Add idempotent `PRAGMA table_info(quizzes)` migrations for `message_id INTEGER`, `reaction_only INTEGER NOT NULL DEFAULT 0`, `max_winners INTEGER DEFAULT 1`, `winner_count INTEGER NOT NULL DEFAULT 0`. Update `_row_to_dict`, `create_quiz`, add `set_quiz_message_id`, `close_quiz_by_id`, `get_active_reaction_quiz`, extract shared `_evaluate_attempt(self, conn, row, user_id, guess)`, make `submit_answer` return `("reaction_only", quiz)` when `quiz["reaction_only"]` is True, and implement `submit_reaction_answer` with `BEGIN IMMEDIATE` atomic locking and `max_winners` closing (`active = 0` when `max_winners is not None and new_winner_count >= max_winners`).

- [ ] **Step 4: Run it and confirm it passes**

Run: `pytest tests/test_quiz_store.py`
Expected: PASS, 4 passed.

- [ ] **Step 5: Commit**

```bash
git add quiz/store.py tests/test_quiz_store.py
git commit -m "feat(quiz): add reaction quiz columns, winner limits, and atomic reaction attempts"
```

---

### Task 2: `quiz/service.py` Validation, Reaction Publishing, Rollback & 20s Congrats

**Files:**
- Modify: `quiz/service.py:1-148`
- Test: `tests/test_quiz_service.py`

**Covers:** Reaction-only option quizzes (`🇦`–`🇩`), answer hiding while open, 20-second `delete_after` congratulation payload, unrelated emoji ignoring, and permission-failure rollback.

**Interfaces:**
- Consumes: `QuizStore` methods from Task 1 (`quiz/store.py`)
- Produces in `quiz/service.py`:
  - `OPTION_EMOJIS = ("🇦", "🇧", "🇨", "🇩")`, `OPTION_LABELS = ("A", "B", "C", "D")`
  - `format_winner_rule(max_winners: Optional[int], winner_count: int = 0) -> str`
  - `validate_quiz_inputs(question: str, correct_answer: str, options: Optional[List[str]] = None) -> Tuple[bool, Optional[Dict[str, Any]], Optional[discord.Embed]]`
  - `build_quiz_embed(quiz: Dict[str, Any], creator_name: str, prefix: str, closed: bool = False) -> discord.Embed`
  - `async def publish_quiz_to_channel(bot: commands.Bot, guild: discord.Guild, channel: discord.abc.Messageable, creator: discord.abc.User, question: str, correct_answer: str, options: Optional[List[str]] = None, max_winners: Optional[int] = 1) -> Tuple[bool, Optional[Dict[str, Any]], Optional[discord.Message], discord.Embed]`
  - `handle_quiz_guess(...) -> Optional[discord.Embed]`
  - `handle_quiz_reaction(quiz_store: QuizStore, eco_ledger: EcoLedger, guild_id: int, message_id: int, user_id: int, user_mention: str, emoji: str) -> Optional[Dict[str, Any]]`
  - Consumed by Task 3, Task 4, Task 5, Task 6.

- [ ] **Step 1: Write the failing tests**

```python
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
            raise discord.HTTPException(SimpleNamespace(status=403, reason="Forbidden"), "Missing Add Reactions")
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
    assert ok is False and "at least 2" in err.description

    ok2, _, err2 = validate_quiz_inputs("Q?", "Z", ["Red", "Blue"])
    assert ok2 is False and "match one of the options" in err2.description


def test_publish_reaction_quiz_adds_emojis_and_rolls_back_on_reaction_error(tmp_path):
    store = QuizStore(str(tmp_path / "quiz.db"))
    bot = SimpleNamespace(quiz_store=store, engine=SimpleNamespace(config={"quiz_reward_min": 300, "quiz_reward_max": 300}))
    guild = SimpleNamespace(id=1)
    creator = SimpleNamespace(id=99, display_name="Admin")

    bad_channel = FakeChannel(10, fail_reaction_on=OPTION_EMOJIS[1])
    ok, quiz, msg, err = asyncio.run(
        publish_quiz_to_channel(bot, guild, bad_channel, creator, "Color?", "B", ["Red", "Blue"], max_winners=2)
    )
    assert ok is False
    assert quiz is None and msg is None
    assert "reaction" in err.description.lower()
    assert store.get_active_quiz(10) is None
    assert bad_channel.sent[0][1].deleted is True

    good_channel = FakeChannel(10)
    ok2, quiz2, msg2, _ = asyncio.run(
        publish_quiz_to_channel(bot, guild, good_channel, creator, "Color?", "B", ["Red", "Blue"], max_winners=2)
    )
    assert ok2 is True
    assert msg2.reactions == ["🇦", "🇧"]
    assert quiz2["message_id"] == msg2.id
    assert quiz2["reaction_only"] is True
    assert quiz2["max_winners"] == 2


def test_handle_quiz_reaction_ignores_unrelated_hides_answer_until_close_and_blocks_typing(tmp_path):
    store = QuizStore(str(tmp_path / "quiz.db"))
    ledger = EcoLedger(str(tmp_path / "eco.db"))
    quiz = store.create_quiz(1, 10, 99, "Color?", ["Red", "Blue"], "Blue", 350, reaction_only=True, max_winners=2)
    store.set_quiz_message_id(quiz["quiz_id"], 777)

    typed = handle_quiz_guess(store, ledger, 1, 10, SimpleNamespace(id=5, mention="<@5>"), "Blue", via_message=False)
    assert typed is not None and "reaction-only" in typed.description.lower()
    assert handle_quiz_guess(store, ledger, 1, 10, SimpleNamespace(id=5, mention="<@5>"), "Blue", via_message=True) is None

    ignored = handle_quiz_reaction(store, ledger, 1, 777, 5, "<@5>", "😂")
    assert ignored["status"] == "ignored_emoji"

    win1 = handle_quiz_reaction(store, ledger, 1, 777, 5, "<@5>", "🇧")
    assert win1["status"] == "correct"
    assert win1["delete_after"] == 20.0
    assert win1["closed"] is False
    assert "Blue" not in win1["embed"].description
    assert ledger.get_account(1, 5)["wallet"] == 350

    dup = handle_quiz_reaction(store, ledger, 1, 777, 5, "<@5>", "🇦")
    assert dup["status"] == "already_attempted"
    assert dup["remove_reaction"] is True

    win2 = handle_quiz_reaction(store, ledger, 1, 777, 6, "<@6>", "🇧")
    assert win2["status"] == "correct"
    assert win2["delete_after"] == 20.0
    assert win2["closed"] is True
    assert "Blue" in win2["embed"].description
    assert ledger.get_account(1, 6)["wallet"] == 350
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `pytest tests/test_quiz_service.py`
Expected: FAIL with `ImportError: cannot import name 'OPTION_EMOJIS' from 'quiz.service'`.

- [ ] **Step 3: Implement validation, publishing rollback, and reaction handlers in `quiz/service.py:1-148`**

Define `OPTION_EMOJIS`, `OPTION_LABELS`, `format_winner_rule`, `validate_quiz_inputs`, `build_quiz_embed` (keep `create_quiz_and_embed` intact for legacy/no-option paths, delegating to `validate_quiz_inputs` + `build_quiz_embed`), `publish_quiz_to_channel` (rolling back `store.close_quiz_by_id` + best-effort `msg.delete()` if `add_reaction` raises `discord.HTTPException`), `handle_quiz_guess` handling `"reaction_only"`, and `handle_quiz_reaction` hiding `correct_answer` while `quiz["active"]` remains `True` and setting `delete_after: 20.0`.

- [ ] **Step 4: Run it and confirm it passes**

Run: `pytest tests/test_quiz_service.py`
Expected: PASS, 3 passed.

- [ ] **Step 5: Commit**

```bash
git add quiz/service.py tests/test_quiz_service.py
git commit -m "feat(quiz): add reaction quiz publishing, rollback, and 20s congrats handler"
```

---

### Task 3: `QuizPlugin` `on_raw_reaction_add` & `on_message` Reaction-Only Guard

**Files:**
- Modify: `plugins/quiz_plugin.py:1-66`
- Test: `tests/test_quiz_plugin.py`

**Covers:** Reaction-based answering via `on_raw_reaction_add`, 20s vanishing congratulation message delivery, best-effort removal of duplicate/wrong reactions, and hot-reload listener cleanup.

**Interfaces:**
- Consumes: `get_quiz_store`, `handle_quiz_guess`, `handle_quiz_reaction`, `build_quiz_embed` from Task 2 (`quiz/service.py`)
- Produces: `QuizPlugin` attaching and unloading `on_message` + `on_raw_reaction_add` listeners in `plugins/quiz_plugin.py`

- [ ] **Step 1: Write the failing tests**

```python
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


class FakeQuizMessage:
    def __init__(self, msg_id):
        self.id = msg_id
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
    quiz = store.create_quiz(1, 10, 99, "Q?", ["OptA", "OptB"], "OptB", 400, reaction_only=True, max_winners=1)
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
    asyncio.run(on_msg(SimpleNamespace(author=SimpleNamespace(bot=False, id=5, mention="<@5>"), guild=SimpleNamespace(id=1), channel=channel, content="OptB")))
    assert channel.sent == []

    # Bot's own reaction ignored
    asyncio.run(on_react(SimpleNamespace(guild_id=1, channel_id=10, message_id=700, user_id=999, member=None, emoji=discord.PartialEmoji(name="🇧"))))
    assert channel.sent == []

    # Wrong reaction removes reaction silently
    asyncio.run(on_react(SimpleNamespace(guild_id=1, channel_id=10, message_id=700, user_id=20, member=SimpleNamespace(id=20, bot=False), emoji=discord.PartialEmoji(name="🇦"))))
    assert channel.sent == []
    assert msg_obj.removed == [("🇦", 20)]

    # Correct reaction awards AC, sends 20s vanishing embed, edits closed quiz footer
    asyncio.run(on_react(SimpleNamespace(guild_id=1, channel_id=10, message_id=700, user_id=21, member=SimpleNamespace(id=21, bot=False, mention="<@21>"), emoji=discord.PartialEmoji(name="🇧"))))
    assert len(channel.sent) == 1
    assert channel.sent[0][1] == 20.0
    assert ledger.get_account(1, 21)["wallet"] == 400
    assert len(msg_obj.edited) == 1

    plugin.on_unload()
    assert bot.listeners["on_message"] == []
    assert bot.listeners["on_raw_reaction_add"] == []
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `pytest tests/test_quiz_plugin.py`
Expected: FAIL with `KeyError: 'on_raw_reaction_add'`.

- [ ] **Step 3: Update `plugins/quiz_plugin.py:1-66`**

Skip `on_message` when `active_quiz["reaction_only"]` is True. Register `on_raw_reaction_add` (stored as `bot._quiz_reaction_cb` / `self._reaction_listener`, unloaded alongside `on_message`). On reaction: ignore bot/DM reactions, invoke `handle_quiz_reaction`, send `embed` with `delete_after=20.0` on `"correct"`, update quiz embed when `result["closed"]`, and best-effort remove reaction (`try/except discord.HTTPException`) when `result.get("remove_reaction")` is True using `payload.member or discord.Object(id=payload.user_id)`.

- [ ] **Step 4: Run it and confirm it passes**

Run: `pytest tests/test_quiz_plugin.py`
Expected: PASS, 1 passed.

- [ ] **Step 5: Commit**

```bash
git add plugins/quiz_plugin.py tests/test_quiz_plugin.py
git commit -m "feat(quiz): attach on_raw_reaction_add listener with 20s congrats and reload cleanup"
```

---

### Task 4: Discord UI Views & Modals (`quiz/view.py`)

**Files:**
- Create: `quiz/view.py`
- Test: `tests/test_quiz_views.py`

**Covers:** Admin winner-mode selection (`1 Winner`, `Multiple (Unlimited)`, `Specific Count`), `WinnerCountModal` validation, `QuizCreateModal` (3 fields), and `QuizButtonPanelView` (`Create Quiz`, `Close Active Quiz`, `Refresh`).

**Interfaces:**
- Consumes: `get_quiz_store`, `validate_quiz_inputs`, `publish_quiz_to_channel` from Task 2 (`quiz/service.py`) and `is_rank_admin` (`rank/rankcmd.py`)
- Produces in `quiz/view.py`:
  - `WinnerCountModal(discord.ui.Modal)`
  - `QuizWinnerModeView(discord.ui.View)`
  - `QuizCreateModal(discord.ui.Modal)`
  - `QuizButtonPanelView(discord.ui.View)`
  - `build_quizbutton_panel_embed(quiz_store: QuizStore, channel_id: int, prefix: str) -> discord.Embed`
  - Consumed by Task 5 and Task 6.

- [ ] **Step 1: Write the failing tests**

```python
import asyncio
from types import SimpleNamespace
import discord
from quiz.store import QuizStore
from quiz.view import (
    QuizButtonPanelView,
    QuizCreateModal,
    QuizWinnerModeView,
    WinnerCountModal,
    build_quizbutton_panel_embed,
)


def test_build_quizbutton_panel_embed_shows_active_and_empty_states(tmp_path):
    store = QuizStore(str(tmp_path / "quiz.db"))
    empty = build_quizbutton_panel_embed(store, 10, "!")
    assert "no active quiz" in empty.description.lower()

    store.create_quiz(1, 10, 99, "Capital?", ["Paris", "Rome"], "Paris", 400, reaction_only=True, max_winners=3)
    active = build_quizbutton_panel_embed(store, 10, "!")
    assert "Capital?" in active.description
    assert "0 / 3" in str(active.fields)


def test_quiz_views_enforce_admin_check_and_winner_count_validation(tmp_path):
    async def run():
        store = QuizStore(str(tmp_path / "quiz.db"))
        bot = SimpleNamespace(quiz_store=store, engine=SimpleNamespace(config={"command_prefix": "!"}))
        guild = SimpleNamespace(id=1)
        channel = SimpleNamespace(id=10)
        creator = SimpleNamespace(id=99, display_name="Admin", guild_permissions=discord.Permissions(manage_guild=True))
        other_user = SimpleNamespace(id=55, guild_permissions=discord.Permissions(manage_guild=True))

        view = QuizWinnerModeView(
            bot=bot, guild=guild, channel=channel, creator=creator,
            question="Q?", correct_answer="A", options=["Opt1", "Opt2"],
        )
        replies = []

        class FakeResp:
            async def send_message(self, content=None, *, embed=None, ephemeral=False, view=None):
                replies.append((content, embed, ephemeral, view))

        bad_inter = SimpleNamespace(user=other_user, response=FakeResp())
        assert await view.interaction_check(bad_inter) is False
        assert replies[-1][2] is True

        modal = WinnerCountModal(on_count=lambda inter, n: asyncio.sleep(0))
        modal.count_input._value = "0"
        await modal.on_submit(SimpleNamespace(user=creator, response=FakeResp()))
        assert replies[-1][2] is True
        assert "whole number" in replies[-1][1].description.lower() or "at least 1" in replies[-1][1].description.lower()

        c_modal = QuizCreateModal(bot=bot, guild=guild, channel=channel, creator=creator)
        c_modal.question_input._value = "One option?"
        c_modal.options_input._value = "Only one"
        c_modal.answer_input._value = "Only one"
        await c_modal.on_submit(SimpleNamespace(user=creator, response=FakeResp()))
        assert replies[-1][2] is True
        assert "at least 2" in replies[-1][1].description.lower()

        panel = QuizButtonPanelView(bot=bot, guild=guild, channel=channel, creator=creator, prefix="!")
        assert panel.close_btn.disabled is True
        assert len(c_modal.children) <= 5

    asyncio.run(run())
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `pytest tests/test_quiz_views.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'quiz.view'`.

- [ ] **Step 3: Implement `quiz/view.py`**

Implement `WinnerCountModal` (`TextInput` validating integer `>= 1`), `QuizWinnerModeView` (`1 Winner`, `Multiple (Unlimited)`, `Specific Count` buttons, `interaction_check` guarding `creator.id`, `on_timeout` disabling items, optional `source_message` cleanup for prefix prompts and `on_published` callback), `QuizCreateModal` (3 `TextInput` fields: `question_input`, `options_input` paragraph optional, `answer_input`), `build_quizbutton_panel_embed`, and `QuizButtonPanelView` (`Create Quiz`, `Close Active Quiz`, `Refresh`, guarding `creator.id` and `is_rank_admin(interaction.user)`).

- [ ] **Step 4: Run it and confirm it passes**

Run: `pytest tests/test_quiz_views.py`
Expected: PASS, 2 passed.

- [ ] **Step 5: Commit**

```bash
git add quiz/view.py tests/test_quiz_views.py
git commit -m "feat(quiz): add winner-mode prompt and quizbutton interactive views/modals"
```

---

### Task 5: Wire Winner-Mode Prompt & Reaction-Only Notice into `!quiz` and `/quiz`

**Files:**
- Modify: `commands/quiz/quiz.py:30-88`
- Modify: `slash_commands/quiz/quiz.py:22-89`
- Test: `tests/test_quiz_commands.py`

**Covers:** Admin choosing `1 Winner` / `Multiple` / `Count` when posting 2–4 option quizzes via `!quiz create` and `/quiz create`; blocking `!quiz answer` and `/quiz answer` on reaction-only quizzes.

**Interfaces:**
- Consumes: `validate_quiz_inputs`, `publish_quiz_to_channel`, `handle_quiz_guess` from Task 2 (`quiz/service.py`) and `QuizWinnerModeView` from Task 4 (`quiz/view.py`)

- [ ] **Step 1: Write the failing tests**

```python
import asyncio
from types import SimpleNamespace
import discord
from commands.quiz.quiz import QuizCommand
from quiz.store import QuizStore
from quiz.view import QuizWinnerModeView
from slash_commands.quiz.quiz import QuizSlashGroup


def test_prefix_quiz_create_with_options_shows_winner_mode_view_and_answer_blocks_reaction_only(tmp_path):
    store = QuizStore(str(tmp_path / "quiz.db"))
    bot = SimpleNamespace(quiz_store=store, engine=SimpleNamespace(config={"command_prefix": "!"}))
    cmd = QuizCommand(bot=bot, logger=SimpleNamespace(info=lambda *a: None), config={"command_prefix": "!"})

    replies = []
    class FakeMsg:
        pass
    async def reply(content=None, *, embed=None, view=None, delete_after=None, mention_author=False):
        replies.append((embed, view, delete_after))
        return FakeMsg()

    ctx = SimpleNamespace(
        guild=SimpleNamespace(id=1),
        channel=SimpleNamespace(id=10),
        author=SimpleNamespace(id=99, display_name="Admin", guild_permissions=discord.Permissions(manage_guild=True)),
        reply=reply,
    )
    asyncio.run(cmd.execute(ctx, "create", "2+2?", "|", "3", "|", "4", "|", "B"))
    assert len(replies) == 1
    assert isinstance(replies[0][1], QuizWinnerModeView)
    assert store.get_active_quiz(10) is None

    q = store.create_quiz(1, 10, 99, "2+2?", ["3", "4"], "4", 400, reaction_only=True, max_winners=1)
    store.set_quiz_message_id(q["quiz_id"], 901)
    asyncio.run(cmd.execute(ctx, "answer", "B"))
    assert "reaction-only" in replies[-1][0].description.lower()
    assert replies[-1][2] == 10.0


def test_slash_quiz_create_with_options_sends_ephemeral_winner_mode_view(tmp_path):
    store = QuizStore(str(tmp_path / "quiz.db"))
    bot = SimpleNamespace(quiz_store=store, engine=SimpleNamespace(config={"command_prefix": "!"}))
    group = QuizSlashGroup(bot=bot, logger=SimpleNamespace(info=lambda *a: None), config={"command_prefix": "!"}).build_command()
    create_sub = group.get_command("create")

    sent = []
    class FakeResp:
        async def send_message(self, content=None, *, embed=None, view=None, ephemeral=False):
            sent.append((embed, view, ephemeral))

    inter = SimpleNamespace(
        guild=SimpleNamespace(id=1),
        channel=SimpleNamespace(id=10),
        channel_id=10,
        user=SimpleNamespace(id=99, display_name="Admin", guild_permissions=discord.Permissions(manage_guild=True)),
        response=FakeResp(),
    )
    asyncio.run(create_sub.callback(inter, question="Sky?", correct_answer="A", option_a="Blue", option_b="Red"))
    assert len(sent) == 1
    assert isinstance(sent[0][1], QuizWinnerModeView)
    assert sent[0][2] is True
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `pytest tests/test_quiz_commands.py`
Expected: FAIL because `QuizCommand` / `QuizSlashGroup` publish directly without returning `QuizWinnerModeView`.

- [ ] **Step 3: Update `commands/quiz/quiz.py:30-88` and `slash_commands/quiz/quiz.py:22-89`**

Validate with `validate_quiz_inputs(...)`. When `data["options"]` has 2–4 items, present `QuizWinnerModeView` (ephemeral for `/quiz create`; in-channel reply with `source_message` wired for cleanup on `!quiz create`). When 0 options, keep direct free-text quiz creation. On `quiz answer`, reply ephemerally (slash) or `delete_after=10.0` (prefix) when `embed` indicates `"Reaction-Only Quiz"`.

- [ ] **Step 4: Run it and confirm it passes**

Run: `pytest tests/test_quiz_commands.py`
Expected: PASS, 2 passed.

- [ ] **Step 5: Commit**

```bash
git add commands/quiz/quiz.py slash_commands/quiz/quiz.py tests/test_quiz_commands.py
git commit -m "feat(quiz): wire winner-mode prompt and reaction-only guard into quiz commands"
```

---

### Task 6: Add `!quizbutton` / `/quizbutton` Commands and Update Admin Help

**Files:**
- Create: `commands/quiz/quizbutton.py`
- Create: `slash_commands/quiz/quizbutton.py`
- Modify: `helper.py:671-677`
- Test: `tests/test_quizbutton_commands.py`

**Covers:** Admin-only `!quizbutton` and `/quizbutton` interactive wizard panel and admin help listing.

**Interfaces:**
- Consumes: `get_quiz_store` (`quiz/service.py`), `QuizButtonPanelView`, `build_quizbutton_panel_embed` from Task 4 (`quiz/view.py`), `is_rank_admin` (`rank/rankcmd.py`)
- Produces: `QuizButtonCommand` (`commands/quiz/quizbutton.py`), `QuizButtonSlashCommand` (`slash_commands/quiz/quizbutton.py`)

- [ ] **Step 1: Write the failing tests**

```python
import asyncio
from types import SimpleNamespace
import discord
from commands.quiz.quizbutton import QuizButtonCommand
from helper import build_admin_help_embed
from quiz.store import QuizStore
from quiz.view import QuizButtonPanelView
from slash_commands.quiz.quizbutton import QuizButtonSlashCommand


def test_quizbutton_prefix_and_slash_require_admin_and_open_panel(tmp_path):
    store = QuizStore(str(tmp_path / "quiz.db"))
    bot = SimpleNamespace(quiz_store=store, user=SimpleNamespace(name="Archy"), engine=SimpleNamespace(config={"command_prefix": "!"}))
    prefix_cmd = QuizButtonCommand(bot=bot, logger=SimpleNamespace(), config={"command_prefix": "!"})
    slash_builder = QuizButtonSlashCommand(bot=bot, logger=SimpleNamespace(), config={"command_prefix": "!"})
    slash_cmd = slash_builder.build_command()

    assert prefix_cmd.admin_only is True
    assert slash_builder.admin_only is True
    assert slash_cmd.default_permissions == discord.Permissions(manage_guild=True)

    replies = []
    async def reply(content=None, *, embed=None, view=None, mention_author=False):
        replies.append((embed, view))

    non_admin_ctx = SimpleNamespace(
        guild=SimpleNamespace(id=1),
        channel=SimpleNamespace(id=10),
        author=SimpleNamespace(id=2, guild_permissions=discord.Permissions.none()),
        reply=reply,
    )
    asyncio.run(prefix_cmd.execute(non_admin_ctx))
    assert "Permission Denied" in replies[-1][0].title

    admin_ctx = SimpleNamespace(
        guild=SimpleNamespace(id=1),
        channel=SimpleNamespace(id=10),
        author=SimpleNamespace(id=99, guild_permissions=discord.Permissions(manage_guild=True)),
        reply=reply,
    )
    asyncio.run(prefix_cmd.execute(admin_ctx))
    assert isinstance(replies[-1][1], QuizButtonPanelView)

    slash_sent = []
    class FakeResp:
        async def send_message(self, content=None, *, embed=None, view=None, ephemeral=False):
            slash_sent.append((embed, view, ephemeral))

    inter = SimpleNamespace(
        guild=SimpleNamespace(id=1),
        channel=SimpleNamespace(id=10),
        channel_id=10,
        user=SimpleNamespace(id=99, guild_permissions=discord.Permissions(manage_guild=True)),
        response=FakeResp(),
    )
    asyncio.run(slash_cmd.callback(inter))
    assert isinstance(slash_sent[-1][1], QuizButtonPanelView)
    assert slash_sent[-1][2] is True

    help_embed = build_admin_help_embed(
        bot, "!", SimpleNamespace(commands={"quizbutton": prefix_cmd}), SimpleNamespace(commands={"quizbutton": slash_builder})
    )
    assert "quizbutton" in str(help_embed.fields)
```

- [ ] **Step 2: Run it and confirm it fails**

Run: `pytest tests/test_quizbutton_commands.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'commands.quiz.quizbutton'`.

- [ ] **Step 3: Create `commands/quiz/quizbutton.py`, `slash_commands/quiz/quizbutton.py`, and update `helper.py:671-677`**

Model `QuizButtonCommand` on `commands/eco/eco_admin.py` (`admin_only = True`, `category = "Quiz"`, `is_rank_admin` check, sends `build_quizbutton_panel_embed` + `QuizButtonPanelView`) and `QuizButtonSlashCommand` on `slash_commands/eco/eco_admin.py` (`admin_only = True`, `category = "Quiz"`, `default_permissions=discord.Permissions(manage_guild=True)`, sends ephemeral panel). Update `helper.py:674-675` to include `` `{prefix}quizbutton` / `/quizbutton` `` under `Admin Subcommands` / admin help.

- [ ] **Step 4: Run full test suite and confirm it passes**

Run: `pytest`
Expected: PASS across all test files (`tests/test_quiz_store.py`, `tests/test_quiz_service.py`, `tests/test_quiz_plugin.py`, `tests/test_quiz_views.py`, `tests/test_quiz_commands.py`, `tests/test_quizbutton_commands.py`).

- [ ] **Step 5: Commit**

```bash
git add commands/quiz/quizbutton.py slash_commands/quiz/quizbutton.py helper.py tests/test_quizbutton_commands.py
git commit -m "feat(quiz): add !quizbutton and /quizbutton interactive admin commands"
```
