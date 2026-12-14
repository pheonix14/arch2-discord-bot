import os
import random
from typing import Any, Dict, List, Optional, Tuple

import discord
from discord.ext import commands

from eco.ledger import EcoLedger
from helper import build_embed
from quiz.store import QuizStore

OPTION_EMOJIS: Tuple[str, ...] = ("🇦", "🇧", "🇨", "🇩")
OPTION_LABELS: Tuple[str, ...] = ("A", "B", "C", "D")
CONGRATS_DELETE_AFTER: float = 20.0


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


def format_winner_rule(max_winners: Optional[int], winner_count: int = 0) -> str:
    """Return a concise label describing the quiz winner limit and progress."""
    if max_winners is None:
        return f"Multiple ({winner_count} won)" if winner_count > 0 else "Multiple (Unlimited)"
    if max_winners == 1:
        return "1 Winner"
    if winner_count > 0:
        return f"{winner_count} / {max_winners} Winners"
    return f"First {max_winners} Winners"


def validate_quiz_inputs(
    question: str,
    correct_answer: str,
    options: Optional[List[str]] = None,
) -> Tuple[bool, Optional[Dict[str, Any]], Optional[discord.Embed]]:
    """Validate quiz fields before prompting or storing a quiz."""
    clean_question = question.strip()
    clean_options = [opt.strip() for opt in (options or []) if opt and opt.strip()]
    if not clean_question:
        return False, None, build_embed("Invalid Quiz", "Question cannot be empty.")
    if clean_options and len(clean_options) < 2:
        return (
            False,
            None,
            build_embed("Invalid Quiz", "Provide at least 2 options or leave options blank."),
        )
    if len(clean_options) > 4:
        return False, None, build_embed("Invalid Quiz", "A quiz can have at most 4 options.")

    resolved_answer = _resolve_correct_answer(correct_answer, clean_options)
    if not resolved_answer:
        return False, None, build_embed("Invalid Quiz", "Correct answer cannot be empty.")

    if clean_options:
        matched = any(opt.lower() == resolved_answer.lower() for opt in clean_options)
        if not matched:
            return (
                False,
                None,
                build_embed(
                    "Invalid Quiz",
                    "Correct answer must match one of the options (or A/B/C/D).",
                ),
            )

    return (
        True,
        {
            "question": clean_question,
            "options": clean_options,
            "correct_answer": resolved_answer,
        },
        None,
    )


def build_quiz_embed(
    quiz: Dict[str, Any],
    creator_name: str,
    prefix: str,
    closed: bool = False,
) -> discord.Embed:
    """Render the public embed for an active or closed quiz."""
    options = quiz.get("options") or []
    is_reaction = bool(quiz.get("reaction_only")) and bool(options)
    desc_lines = [f"**{quiz['question']}**"]
    if options:
        desc_lines.append("")
        for idx, opt in enumerate(options):
            if is_reaction:
                desc_lines.append(f"{OPTION_EMOJIS[idx]} **{OPTION_LABELS[idx]}.** {opt}")
            else:
                desc_lines.append(f"{OPTION_LABELS[idx]}. {opt}")

    if is_reaction:
        emojis = " ".join(OPTION_EMOJIS[: len(options)])
        how_to_answer = (
            "Quiz closed."
            if closed
            else f"React **once only** with {emojis} below (typing is disabled)."
        )
    else:
        how_to_answer = (
            "Quiz closed."
            if closed
            else f"`{prefix}quiz answer <answer>`, `/quiz answer`, or reply in chat"
        )

    winner_rule = format_winner_rule(quiz.get("max_winners"), int(quiz.get("winner_count", 0)))
    footer = f"Created by {creator_name} | Closed" if closed else f"Created by {creator_name}"
    return build_embed(
        title=f"Quiz #{quiz['quiz_id']}",
        description="\n".join(desc_lines),
        fields=[
            ("Reward", f"{quiz['reward_amount']} AC", True),
            ("Winners", winner_rule, True),
            ("How to Answer", how_to_answer, False),
        ],
        footer=footer,
    )


def _get_reward_amount(bot: commands.Bot) -> Tuple[Dict[str, Any], int]:
    engine = getattr(bot, "engine", None)
    config = getattr(engine, "config", {})
    reward_min = int(config.get("quiz_reward_min", 300))
    reward_max = int(config.get("quiz_reward_max", 500))
    return config, random.randint(reward_min, reward_max)


def create_quiz_and_embed(
    bot: commands.Bot,
    guild: discord.Guild,
    channel_id: int,
    creator: discord.abc.User,
    question: str,
    correct_answer: str,
    options: Optional[List[str]] = None,
    max_winners: Optional[int] = 1,
    reaction_only: bool = False,
) -> Tuple[bool, discord.Embed]:
    """Validate, persist, and build the embed for a quiz without sending it."""
    ok, data, err = validate_quiz_inputs(question, correct_answer, options)
    if not ok or data is None:
        return False, err or build_embed("Invalid Quiz", "Invalid quiz parameters.")

    config, reward_amount = _get_reward_amount(bot)
    store = get_quiz_store(bot)
    quiz = store.create_quiz(
        guild_id=guild.id,
        channel_id=channel_id,
        creator_id=creator.id,
        question=data["question"],
        options=data["options"],
        correct_answer=data["correct_answer"],
        reward_amount=reward_amount,
        reaction_only=reaction_only,
        max_winners=max_winners,
    )
    prefix = config.get("command_prefix", "!")
    return True, build_quiz_embed(quiz, creator.display_name, prefix)


async def publish_quiz_to_channel(
    bot: commands.Bot,
    guild: discord.Guild,
    channel: discord.abc.Messageable,
    creator: discord.abc.User,
    question: str,
    correct_answer: str,
    options: Optional[List[str]] = None,
    max_winners: Optional[int] = 1,
) -> Tuple[bool, Optional[Dict[str, Any]], Optional[discord.Message], discord.Embed]:
    """Create a quiz, post it to the channel, attach reaction emojis if MCQ, and bind message_id."""
    ok, data, err = validate_quiz_inputs(question, correct_answer, options)
    if not ok or data is None:
        return False, None, None, err or build_embed("Invalid Quiz", "Invalid quiz parameters.")

    clean_options = data["options"]
    is_reaction = bool(clean_options)
    config, reward_amount = _get_reward_amount(bot)
    store = get_quiz_store(bot)
    channel_id = int(getattr(channel, "id"))
    quiz = store.create_quiz(
        guild_id=guild.id,
        channel_id=channel_id,
        creator_id=creator.id,
        question=data["question"],
        options=clean_options,
        correct_answer=data["correct_answer"],
        reward_amount=reward_amount,
        reaction_only=is_reaction,
        max_winners=max_winners,
    )
    prefix = config.get("command_prefix", "!")
    embed = build_quiz_embed(quiz, creator.display_name, prefix)

    try:
        msg = await channel.send(embed=embed)
    except discord.HTTPException:
        store.close_quiz_by_id(quiz["quiz_id"])
        return False, None, None, build_embed("Quiz Post Failed", "Failed to post quiz message.")

    if is_reaction:
        for emoji in OPTION_EMOJIS[: len(clean_options)]:
            try:
                await msg.add_reaction(emoji)
            except discord.HTTPException:
                store.close_quiz_by_id(quiz["quiz_id"])
                try:
                    await msg.delete()
                except discord.HTTPException:
                    pass
                return (
                    False,
                    None,
                    None,
                    build_embed(
                        "Reaction Setup Failed",
                        "Could not add reaction emojis to the quiz message. Ensure Add Reactions permission is enabled.",
                    ),
                )

    store.set_quiz_message_id(quiz["quiz_id"], msg.id)
    quiz["message_id"] = msg.id
    return True, quiz, msg, embed


def _build_congrats_embed(
    quiz: Dict[str, Any],
    user_mention: str,
    reward: int,
    wallet: int,
    closed: bool,
) -> discord.Embed:
    if closed:
        title = f"Quiz #{quiz['quiz_id']} Solved"
        desc = f"{user_mention} answered correctly (`{quiz['correct_answer']}`) and won {reward} AC!"
    else:
        title = f"Quiz #{quiz['quiz_id']} Winner!"
        desc = f"{user_mention} reacted with the correct answer and won {reward} AC!"

    fields: List[Tuple[str, str, bool]] = [
        ("Reward", f"{reward} AC", True),
        ("New Wallet", f"{wallet} AC", True),
    ]
    if not closed:
        max_winners = quiz.get("max_winners")
        winner_count = int(quiz.get("winner_count", 0))
        if max_winners is None:
            status_text = f"{winner_count} winner(s) so far — quiz remains open."
        else:
            remaining = max(0, int(max_winners) - winner_count)
            status_text = f"{remaining} winner slot(s) remaining."
        fields.append(("Status", status_text, False))

    return build_embed(title=title, description=desc, fields=fields)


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

    if status == "reaction_only":
        if via_message:
            return None
        return build_embed(
            "Reaction-Only Quiz",
            "This quiz is reaction-only. React with one of the option emojis on the quiz message!",
        )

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
    return _build_congrats_embed(
        quiz=quiz,
        user_mention=user.mention,
        reward=reward,
        wallet=acc["wallet"],
        closed=not quiz["active"],
    )


def handle_quiz_reaction(
    quiz_store: QuizStore,
    eco_ledger: EcoLedger,
    guild_id: int,
    message_id: int,
    user_id: int,
    user_mention: str,
    emoji: str,
) -> Optional[Dict[str, Any]]:
    """Process one user's emoji reaction against an active reaction-only quiz."""
    active_quiz = quiz_store.get_active_reaction_quiz(message_id)
    if active_quiz is None:
        return None

    options = active_quiz.get("options") or []
    valid_emojis = OPTION_EMOJIS[: len(options)]
    if emoji not in valid_emojis:
        return {"status": "ignored_emoji"}

    guess_label = OPTION_LABELS[valid_emojis.index(emoji)]
    status, quiz = quiz_store.submit_reaction_answer(message_id, user_id, guess_label)
    if status == "no_quiz" or quiz is None:
        return None

    if status in ("already_attempted", "wrong"):
        return {
            "status": status,
            "quiz": quiz,
            "remove_reaction": True,
        }

    reward = int(quiz["reward_amount"])
    acc = eco_ledger.credit(
        guild_id=guild_id,
        user_id=user_id,
        amount=reward,
        tx_type="quiz_reward",
        note=f"quiz#{quiz['quiz_id']}",
    )
    closed = not quiz["active"]
    embed = _build_congrats_embed(
        quiz=quiz,
        user_mention=user_mention,
        reward=reward,
        wallet=acc["wallet"],
        closed=closed,
    )
    return {
        "status": "correct",
        "quiz": quiz,
        "embed": embed,
        "delete_after": CONGRATS_DELETE_AFTER,
        "closed": closed,
    }
