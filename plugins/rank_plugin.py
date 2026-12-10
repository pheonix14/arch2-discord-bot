import random
from typing import Any, Dict

import discord

from helper import build_embed, get_preference_store, is_command_message
from plugin import BasePlugin
from rank.rankcmd import current_period_keys, get_rank_store


class RankPlugin(BasePlugin):
    name = "rank"
    version = "1.0.0"
    enabled = True

    def on_unload(self) -> None:
        bot = getattr(self, "_bot", None)
        listener = getattr(self, "_listener", None)
        if bot is not None and listener is not None:
            bot.remove_listener(listener, "on_message")
            bot._rank_listener_attached = False
            self._listener = None

    def run(self, context: Dict[str, Any]) -> Any:
        bot = context.get("bot")
        if bot is None:
            return {"status": "skipped"}

        old = getattr(bot, "_rank_listener_cb", None)
        if old is not None:
            bot.remove_listener(old, "on_message")

        store = get_rank_store(bot)
        prefs_store = get_preference_store(bot)
        xp_min = int(self.config.get("rank_xp_min", 10))
        xp_max = int(self.config.get("rank_xp_max", 20))
        cooldown = int(self.config.get("rank_cooldown_seconds", 30))

        async def on_message(message: discord.Message) -> None:
            if message.author.bot or message.guild is None:
                return
            if is_command_message(bot, message):
                return

            guild_id = message.guild.id
            settings = store.get_guild_settings(guild_id)
            if not settings["enabled"]:
                return

            allowed_channels = settings["channels"]
            if allowed_channels and message.channel.id not in allowed_channels:
                return

            if not store.can_award_xp(guild_id, message.author.id, cooldown):
                return

            gained = random.randint(xp_min, xp_max)
            old_level, new_level = store.add_xp(
                guild_id=guild_id,
                user_id=message.author.id,
                amount=gained,
                period_keys=current_period_keys(),
            )

            if new_level > old_level:
                user_prefs = prefs_store.get_prefs(guild_id, message.author.id, "rank")
                if user_prefs["muted"] or store.is_user_muted(guild_id, message.author.id):
                    return
                embed = build_embed(
                    title="Level Up",
                    description=f"{message.author.mention} reached Level {new_level}.",
                )
                if user_prefs["dm_enabled"]:
                    try:
                        await message.author.send(embed=embed)
                        return
                    except discord.HTTPException:
                        pass
                try:
                    await message.channel.send(embed=embed)
                except discord.HTTPException as exc:
                    self.logger.warning("Could not send level up message: %s", exc)

        bot.add_listener(on_message, "on_message")
        bot._rank_listener_cb = on_message
        bot._rank_listener_attached = True
        self._bot = bot
        self._listener = on_message
        self.logger.info("RankPlugin message listener attached.")
        return {"status": "attached"}
