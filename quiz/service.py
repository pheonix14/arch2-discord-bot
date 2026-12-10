import os
import random
from typing import List, Optional, Tuple

import discord
from discord.ext import commands

from eco.ledger import EcoLedger
from helper import build_embed
from quiz.store import QuizStore


def get_quiz_store(bot: commands.Bot) -> QuizStore:
    """Return the shared QuizStore attached to the bot, initializing if needed."""
    store = getattr(bot, "quiz_store", None)
    if store is not None:
        return store

    engine = getattr(bot, "engine", None)
    base_dir = getattr(engine, "base_dir", os.getcwd())
    config = getattr(engine, "config", {})
    rel_db = config.get("quiz_db_path", "data/quiz.db")
    store = QuizStore(os.path.join(base_dir, rel_db))
    bot.quiz_store = store
    return store


def _resolve_correct_answer(correct_answer: str, options: List[str]) -> str:
    clean = correct_answer.strip()
    if not options:
        return clean

    label_map = {"a": 0, "b": 1, "c": 2, "d": 3, "1": 0, "2": 1, "3": 2, "4": 3}
    idx = label_map.get(clean.lower())
    if idx is not None and idx < len(options):
        return options[idx]
    return clean


def create_quiz_and_embed(
    bot: commands.Bot,
    guild: discord.Guild,
    channel_id: int,
    creator: discord.abc.User,
    question: str,
    correct_answer: str,
    options: Optional[List[str]] = None,
) -> Tuple[bool, discord.Embed]:
    clean_question = question.strip()
    clean_options = [opt.strip() for opt in (options or []) if opt and opt.strip()]
    if not clean_question:
        return False, build_embed("Invalid Quiz", "Question cannot be empty.")
    if clean_options and len(clean_options) < 2:
        return False, build_embed("Invalid Quiz", "Provide at least 2 options or leave options blank.")
    if len(clean_options) > 4:
        return False, build_embed("Invalid Quiz", "A quiz can have at most 4 options.")

    resolved_answer = _resolve_correct_answer(correct_answer, clean_options)
    if not resolved_answer:
        return False, build_embed("Invalid Quiz", "Correct answer cannot be empty.")

    if clean_options:
        matched = any(opt.lower() == resolved_answer.lower() for opt in clean_options)
        if not matched:
            return False, build_embed(
                "Invalid Quiz",
                "Correct answer must match one of the options (or A/B/C/D).",
            )

    engine = getattr(bot, "engine", None)
    config = getattr(engine, "config", {})
    reward_min = int(config.get("quiz_reward_min", 300))
    reward_max = int(config.get("quiz_reward_max", 500))
    reward_amount = random.randint(reward_min, reward_max)

    store = get_quiz_store(bot)
    quiz = store.create_quiz(
        guild_id=guild.id,
        channel_id=channel_id,
        creator_id=creator.id,
        question=clean_question,
        options=clean_options,
        correct_answer=resolved_answer,
        reward_amount=reward_amount,
    )

    prefix = config.get("command_prefix", "!")
    desc_lines = [f"**{quiz['question']}**"]
    if quiz["options"]:
        labels = ["A", "B", "C", "D"]
        desc_lines.append("")
        for idx, opt in enumerate(quiz["options"]):
            desc_lines.append(f"{labels[idx]}. {opt}")

    embed = build_embed(
        title=f"Quiz #{quiz['quiz_id']}",
        description="\n".join(desc_lines),
        fields=[
            ("Reward", f"{quiz['reward_amount']} AC", True),
            ("How to Answer", f"`{prefix}quiz answer <answer>`, `/quiz answer`, or reply in chat", False),
        ],
        footer=f"Created by {creator.display_name}",
    )
    return True, embed


def handle_quiz_guess(
    quiz_store: QuizStore,
    eco_ledger: EcoLedger,
    guild_id: int,
    channel_id: int,
    user: discord.abc.User,
    guess: str,
    via_message: bool = False,
) -> Optional[discord.Embed]:
    status, quiz = quiz_store.submit_answer(channel_id, user.id, guess)
    if status == "no_quiz":
        if via_message:
            return None
        return build_embed("No Active Quiz", "There is no active quiz in this channel.")

    if status == "already_attempted":
        if via_message:
            return None
        return build_embed("Attempt Used", "You already submitted an answer for this quiz.")

    if status == "wrong":
        if via_message:
            return None
        return build_embed("Incorrect Answer", "That is not the correct answer.")

    assert quiz is not None
    reward = int(quiz["reward_amount"])
    acc = eco_ledger.credit(
        guild_id=guild_id,
        user_id=user.id,
        amount=reward,
        tx_type="quiz_reward",
        note=f"quiz#{quiz['quiz_id']}",
    )
    return build_embed(
        title=f"Quiz #{quiz['quiz_id']} Solved",
        description=f"{user.mention} answered correctly (`{quiz['correct_answer']}`) and won {reward} AC.",
        fields=[
            ("Reward", f"{reward} AC", True),
            ("New Wallet", f"{acc['wallet']} AC", True),
        ],
    )
