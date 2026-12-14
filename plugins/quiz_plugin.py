from typing import Any, Dict, Optional

import discord

from eco.service import get_eco_ledger
from helper import get_active_prefix, is_command_message
from plugin import BasePlugin
from quiz.service import (
    build_quiz_embed,
    get_quiz_store,
    handle_quiz_guess,
    handle_quiz_reaction,
)


class QuizPlugin(BasePlugin):
    name = "quiz"
    version = "1.1.0"
    enabled = True

    def on_unload(self) -> None:
        bot = getattr(self, "_bot", None)
        listener = getattr(self, "_listener", None)
        reaction_listener = getattr(self, "_reaction_listener", None)
        if bot is not None and listener is not None:
            bot.remove_listener(listener, "on_message")
            bot._quiz_listener_attached = False
            self._listener = None
        if bot is not None and reaction_listener is not None:
            bot.remove_listener(reaction_listener, "on_raw_reaction_add")
            bot._quiz_reaction_attached = False
            self._reaction_listener = None

    @staticmethod
    async def _resolve_channel(bot: Any, channel_id: int) -> Optional[Any]:
        channel = bot.get_channel(channel_id)
        if channel is not None:
            return channel
        try:
            return await bot.fetch_channel(channel_id)
        except discord.HTTPException:
            return None

    @staticmethod
    def _extract_creator_name(
        bot: Any,
        guild_id: int,
        creator_id: int,
        message: Optional[discord.Message],
    ) -> str:
        if message is not None and message.embeds:
            footer = getattr(message.embeds[0].footer, "text", None) or ""
            if footer.startswith("Created by "):
                raw = footer.removeprefix("Created by ").split(" | ", 1)[0].strip()
                if raw:
                    return raw
        guild = bot.get_guild(guild_id)
        if guild is not None:
            member = guild.get_member(creator_id)
            if member is not None:
                return member.display_name
        return f"User {creator_id}"

    def run(self, context: Dict[str, Any]) -> Any:
        bot = context.get("bot")
        if bot is None:
            return {"status": "skipped"}

        old = getattr(bot, "_quiz_listener_cb", None)
        if old is not None:
            bot.remove_listener(old, "on_message")
        old_reaction = getattr(bot, "_quiz_reaction_cb", None)
        if old_reaction is not None:
            bot.remove_listener(old_reaction, "on_raw_reaction_add")

        quiz_store = get_quiz_store(bot)
        eco_ledger = get_eco_ledger(bot)

        async def on_message(message: discord.Message) -> None:
            if message.author.bot or message.guild is None:
                return
            if is_command_message(bot, message):
                return
            active = quiz_store.get_active_quiz(message.channel.id)
            if active is None or active.get("reaction_only"):
                return

            embed = handle_quiz_guess(
                quiz_store=quiz_store,
                eco_ledger=eco_ledger,
                guild_id=message.guild.id,
                channel_id=message.channel.id,
                user=message.author,
                guess=message.content,
                via_message=True,
            )
            if embed is None:
                return
            try:
                await message.channel.send(embed=embed)
            except discord.HTTPException as exc:
                self.logger.warning("Failed to send quiz winner embed: %s", exc)

        async def on_raw_reaction_add(payload: discord.RawReactionActionEvent) -> None:
            if payload.guild_id is None:
                return
            if bot.user is not None and payload.user_id == bot.user.id:
                return
            if payload.member is not None and payload.member.bot:
                return

            user_mention = (
                getattr(payload.member, "mention", None) or f"<@{payload.user_id}>"
            )
            result = handle_quiz_reaction(
                quiz_store=quiz_store,
                eco_ledger=eco_ledger,
                guild_id=payload.guild_id,
                message_id=payload.message_id,
                user_id=payload.user_id,
                user_mention=user_mention,
                emoji=str(payload.emoji),
            )
            if result is None or result.get("status") == "ignored_emoji":
                return

            channel = await self._resolve_channel(bot, payload.channel_id)
            if channel is None:
                return

            if result.get("remove_reaction"):
                try:
                    msg = await channel.fetch_message(payload.message_id)
                    target = payload.member or discord.Object(id=payload.user_id)
                    await msg.remove_reaction(payload.emoji, target)
                except discord.HTTPException:
                    pass
                return

            if result.get("status") != "correct":
                return

            try:
                await channel.send(
                    embed=result["embed"],
                    delete_after=result.get("delete_after", 20.0),
                )
            except discord.HTTPException as exc:
                self.logger.warning("Failed to send quiz congrats embed: %s", exc)

            if result.get("closed"):
                try:
                    msg = await channel.fetch_message(payload.message_id)
                    quiz = result["quiz"]
                    creator_name = self._extract_creator_name(
                        bot, payload.guild_id, quiz["creator_id"], msg
                    )
                    prefix = get_active_prefix(bot, payload.guild_id)
                    closed_embed = build_quiz_embed(
                        quiz=quiz,
                        creator_name=creator_name,
                        prefix=prefix,
                        closed=True,
                    )
                    await msg.edit(embed=closed_embed)
                except discord.HTTPException:
                    pass

        bot.add_listener(on_message, "on_message")
        bot.add_listener(on_raw_reaction_add, "on_raw_reaction_add")
        bot._quiz_listener_cb = on_message
        bot._quiz_listener_attached = True
        bot._quiz_reaction_cb = on_raw_reaction_add
        bot._quiz_reaction_attached = True
        self._bot = bot
        self._listener = on_message
        self._reaction_listener = on_raw_reaction_add
        self.logger.info("QuizPlugin message and reaction listeners attached.")
        return {"status": "attached"}
