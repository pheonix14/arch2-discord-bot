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
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS quiz_attempts (
                    quiz_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    answered_at REAL NOT NULL,
                    PRIMARY KEY (quiz_id, user_id)
                );
                """
            )

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
        try:
            options = json.loads(row["options_json"])
        except Exception:
            options = []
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
    ) -> Dict[str, Any]:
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
                        (guild_id, channel_id, creator_id, question, options_json, correct_answer, reward_amount, active, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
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

    def close_active_quiz(self, channel_id: int) -> bool:
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE quizzes SET active = 0 WHERE channel_id = ? AND active = 1",
                (channel_id,),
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

    def submit_answer(
        self,
        channel_id: int,
        user_id: int,
        guess: str,
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        """Atomically evaluate a user's answer for the active channel quiz.

        Returns (status, quiz_dict) where status is one of:
        'no_quiz', 'already_attempted', 'correct', 'wrong'.
        """
        now = time.time()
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
                attempt = conn.execute(
                    "SELECT 1 FROM quiz_attempts WHERE quiz_id = ? AND user_id = ?",
                    (quiz["quiz_id"], user_id),
                ).fetchone()
                if attempt:
                    conn.execute("ROLLBACK")
                    return "already_attempted", quiz

                conn.execute(
                    "INSERT INTO quiz_attempts (quiz_id, user_id, answered_at) VALUES (?, ?, ?)",
                    (quiz["quiz_id"], user_id, now),
                )

                if self._matches_answer(guess, quiz["options"], quiz["correct_answer"]):
                    conn.execute(
                        "UPDATE quizzes SET active = 0, winner_id = ? WHERE quiz_id = ?",
                        (user_id, quiz["quiz_id"]),
                    )
                    quiz["active"] = False
                    quiz["winner_id"] = user_id
                    conn.execute("COMMIT")
                    return "correct", quiz

                conn.execute("COMMIT")
                return "wrong", quiz
            except Exception:
                conn.execute("ROLLBACK")
                raise
