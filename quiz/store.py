import json
import os
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple


class QuizStore:
    """SQLite-backed store for server quizzes and single-try attempt locks."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS quizzes (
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
                    created_at REAL NOT NULL,
                    message_id INTEGER,
                    reaction_only INTEGER NOT NULL DEFAULT 0,
                    max_winners INTEGER DEFAULT 1,
                    winner_count INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS quiz_attempts (
                    quiz_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    answered_at REAL NOT NULL,
                    PRIMARY KEY (quiz_id, user_id)
                );
                """
            )
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(quizzes)").fetchall()
            }
            if "message_id" not in cols:
                conn.execute("ALTER TABLE quizzes ADD COLUMN message_id INTEGER")
            if "reaction_only" not in cols:
                conn.execute(
                    "ALTER TABLE quizzes ADD COLUMN reaction_only INTEGER NOT NULL DEFAULT 0"
                )
            if "max_winners" not in cols:
                conn.execute(
                    "ALTER TABLE quizzes ADD COLUMN max_winners INTEGER DEFAULT 1"
                )
            if "winner_count" not in cols:
                conn.execute(
                    "ALTER TABLE quizzes ADD COLUMN winner_count INTEGER NOT NULL DEFAULT 0"
                )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_quizzes_message_active ON quizzes(message_id, active)"
            )

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
        try:
            options = json.loads(row["options_json"])
        except Exception:
            options = []
        keys = set(row.keys())
        message_id = row["message_id"] if "message_id" in keys else None
        reaction_only = row["reaction_only"] if "reaction_only" in keys else 0
        max_winners = row["max_winners"] if "max_winners" in keys else 1
        winner_count = row["winner_count"] if "winner_count" in keys else 0
        return {
            "quiz_id": int(row["quiz_id"]),
            "guild_id": int(row["guild_id"]),
            "channel_id": int(row["channel_id"]),
            "creator_id": int(row["creator_id"]),
            "question": row["question"],
            "options": options,
            "correct_answer": row["correct_answer"],
            "reward_amount": int(row["reward_amount"]),
            "active": bool(row["active"]),
            "winner_id": int(row["winner_id"]) if row["winner_id"] is not None else None,
            "created_at": float(row["created_at"]),
            "message_id": int(message_id) if message_id is not None else None,
            "reaction_only": bool(reaction_only),
            "max_winners": int(max_winners) if max_winners is not None else None,
            "winner_count": int(winner_count),
        }

    def create_quiz(
        self,
        guild_id: int,
        channel_id: int,
        creator_id: int,
        question: str,
        options: List[str],
        correct_answer: str,
        reward_amount: int,
        reaction_only: bool = False,
        max_winners: Optional[int] = 1,
        message_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        if max_winners is not None and max_winners < 1:
            raise ValueError("max_winners must be >= 1 or None.")

        now = time.time()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    "UPDATE quizzes SET active = 0 WHERE channel_id = ? AND active = 1",
                    (channel_id,),
                )
                cursor = conn.execute(
                    """
                    INSERT INTO quizzes
                        (guild_id, channel_id, creator_id, question, options_json, correct_answer,
                         reward_amount, active, created_at, message_id, reaction_only, max_winners, winner_count)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, 0)
                    """,
                    (
                        guild_id,
                        channel_id,
                        creator_id,
                        question,
                        json.dumps(options),
                        correct_answer,
                        reward_amount,
                        now,
                        message_id,
                        1 if reaction_only else 0,
                        max_winners,
                    ),
                )
                quiz_id = cursor.lastrowid
                row = conn.execute(
                    "SELECT * FROM quizzes WHERE quiz_id = ?", (quiz_id,)
                ).fetchone()
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return self._row_to_dict(row)

    def set_quiz_message_id(self, quiz_id: int, message_id: int) -> None:
        """Bind the Discord message ID to an existing quiz record."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE quizzes SET message_id = ? WHERE quiz_id = ?",
                (message_id, quiz_id),
            )

    def get_active_quiz(self, channel_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM quizzes
                WHERE channel_id = ? AND active = 1
                ORDER BY quiz_id DESC
                LIMIT 1
                """,
                (channel_id,),
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def get_active_reaction_quiz(self, message_id: int) -> Optional[Dict[str, Any]]:
        """Return the active reaction-only quiz for a Discord message ID, if any."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM quizzes
                WHERE message_id = ? AND active = 1 AND reaction_only = 1
                ORDER BY quiz_id DESC
                LIMIT 1
                """,
                (message_id,),
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def close_active_quiz(self, channel_id: int) -> bool:
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE quizzes SET active = 0 WHERE channel_id = ? AND active = 1",
                (channel_id,),
            )
            return cursor.rowcount > 0

    def close_quiz_by_id(self, quiz_id: int) -> bool:
        """Close a specific quiz by ID (used for rollback or explicit close)."""
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE quizzes SET active = 0 WHERE quiz_id = ? AND active = 1",
                (quiz_id,),
            )
            return cursor.rowcount > 0

    @staticmethod
    def _matches_answer(guess: str, options: List[str], correct_answer: str) -> bool:
        clean_guess = guess.strip().lower()
        clean_correct = correct_answer.strip().lower()
        if not clean_guess:
            return False
        if clean_guess == clean_correct:
            return True

        if options:
            labels = ["a", "b", "c", "d"]
            correct_idx: Optional[int] = None
            for idx, opt in enumerate(options):
                if opt.strip().lower() == clean_correct:
                    correct_idx = idx
                    break
            if correct_idx is not None:
                if clean_guess == labels[correct_idx] or clean_guess == str(correct_idx + 1):
                    return True
        return False

    @staticmethod
    def _matches_reaction_label(guess: str, options: List[str], correct_answer: str) -> bool:
        """Match a reaction option label (A-D) strictly by option index."""
        clean_guess = guess.strip().lower()
        clean_correct = correct_answer.strip().lower()
        label_to_idx = {"a": 0, "b": 1, "c": 2, "d": 3}
        guess_idx = label_to_idx.get(clean_guess)
        if guess_idx is None or guess_idx >= len(options):
            return False
        if options[guess_idx].strip().lower() == clean_correct:
            return True
        if clean_correct in label_to_idx:
            has_text_match = any(opt.strip().lower() == clean_correct for opt in options)
            if not has_text_match:
                return guess_idx == label_to_idx[clean_correct]
        return False

    def _evaluate_attempt(
        self,
        conn: sqlite3.Connection,
        row: sqlite3.Row,
        user_id: int,
        guess: str,
        is_reaction: bool = False,
    ) -> Tuple[str, Dict[str, Any]]:
        quiz = self._row_to_dict(row)
        attempt = conn.execute(
            "SELECT 1 FROM quiz_attempts WHERE quiz_id = ? AND user_id = ?",
            (quiz["quiz_id"], user_id),
        ).fetchone()
        if attempt:
            return "already_attempted", quiz

        conn.execute(
            "INSERT INTO quiz_attempts (quiz_id, user_id, answered_at) VALUES (?, ?, ?)",
            (quiz["quiz_id"], user_id, time.time()),
        )

        matcher = self._matches_reaction_label if is_reaction else self._matches_answer
        if matcher(guess, quiz["options"], quiz["correct_answer"]):
            new_winner_count = quiz["winner_count"] + 1
            new_winner_id = quiz["winner_id"] if quiz["winner_id"] is not None else user_id
            max_winners = quiz["max_winners"]
            should_close = max_winners is not None and new_winner_count >= max_winners
            new_active = 0 if should_close else 1
            conn.execute(
                "UPDATE quizzes SET active = ?, winner_id = ?, winner_count = ? WHERE quiz_id = ?",
                (new_active, new_winner_id, new_winner_count, quiz["quiz_id"]),
            )
            quiz["active"] = bool(new_active)
            quiz["winner_id"] = new_winner_id
            quiz["winner_count"] = new_winner_count
            return "correct", quiz

        return "wrong", quiz

    def _commit_attempt(
        self,
        conn: sqlite3.Connection,
        row: sqlite3.Row,
        user_id: int,
        guess: str,
        is_reaction: bool,
    ) -> Tuple[str, Dict[str, Any]]:
        status, updated_quiz = self._evaluate_attempt(
            conn, row, user_id, guess, is_reaction=is_reaction
        )
        if status == "already_attempted":
            conn.execute("ROLLBACK")
            return status, updated_quiz
        conn.execute("COMMIT")
        return status, updated_quiz

    def submit_answer(
        self,
        channel_id: int,
        user_id: int,
        guess: str,
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        """Atomically evaluate a user's typed answer for the active channel quiz.

        Returns (status, quiz_dict) where status is one of:
        'no_quiz', 'reaction_only', 'already_attempted', 'correct', 'wrong'.
        """
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    """
                    SELECT * FROM quizzes
                    WHERE channel_id = ? AND active = 1
                    ORDER BY quiz_id DESC
                    LIMIT 1
                    """,
                    (channel_id,),
                ).fetchone()
                if not row:
                    conn.execute("ROLLBACK")
                    return "no_quiz", None

                quiz = self._row_to_dict(row)
                if quiz["reaction_only"]:
                    conn.execute("ROLLBACK")
                    return "reaction_only", quiz

                return self._commit_attempt(conn, row, user_id, guess, is_reaction=False)
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def submit_reaction_answer(
        self,
        message_id: int,
        user_id: int,
        guess: str,
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        """Atomically evaluate a user's emoji reaction for a reaction-only quiz.

        Returns (status, quiz_dict) where status is one of:
        'no_quiz', 'already_attempted', 'correct', 'wrong'.
        """
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    """
                    SELECT * FROM quizzes
                    WHERE message_id = ? AND active = 1 AND reaction_only = 1
                    ORDER BY quiz_id DESC
                    LIMIT 1
                    """,
                    (message_id,),
                ).fetchone()
                if not row:
                    conn.execute("ROLLBACK")
                    return "no_quiz", None

                return self._commit_attempt(conn, row, user_id, guess, is_reaction=True)
            except Exception:
                conn.execute("ROLLBACK")
                raise
