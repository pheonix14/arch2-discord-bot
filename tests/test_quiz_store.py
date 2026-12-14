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
            INSERT INTO quizzes (
                guild_id, channel_id, creator_id, question, options_json,
                correct_answer, reward_amount, active, created_at
            )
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
    assert r_quiz is not None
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
    assert q2 is not None
    assert q2["active"] is True
    assert q2["winner_count"] == 1

    assert store.submit_reaction_answer(777, 2, "B")[0] == "already_attempted"

    st3, q3 = store.submit_reaction_answer(777, 3, "B")
    assert st3 == "correct"
    assert q3 is not None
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
        assert q is not None
        assert q["active"] is True

    active = store.get_active_reaction_quiz(888)
    assert active is not None
    assert active["winner_count"] == 3
    assert store.close_quiz_by_id(quiz["quiz_id"]) is True
    assert store.get_active_reaction_quiz(888) is None


def test_reaction_answer_matches_by_option_index_even_with_letter_options(tmp_path):
    store = QuizStore(str(tmp_path / "quiz.db"))
    quiz = store.create_quiz(
        guild_id=1,
        channel_id=10,
        creator_id=99,
        question="Pick first letter",
        options=["B", "C"],
        correct_answer="B",
        reward_amount=300,
        reaction_only=True,
        max_winners=1,
    )
    store.set_quiz_message_id(quiz["quiz_id"], 999)

    wrong_status, _ = store.submit_reaction_answer(999, 101, "B")
    assert wrong_status == "wrong"

    right_status, _ = store.submit_reaction_answer(999, 102, "A")
    assert right_status == "correct"
