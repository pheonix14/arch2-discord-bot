from typing import Any

from discord.ext import commands

from chess.games_filter import (
    AVAILABLE_GAMES,
    add_channel_filter,
    get_guild_filters,
    remove_channel_filter,
)
from command import BasePrefixCommand
from helper import build_embed
from rank.rankcmd import is_rank_admin


class GamesCommand(BasePrefixCommand):
    name = "games"
    description = "List games and configure allowed channels for game commands."
    usage = "games list | games filter <game> [#channel] | games unfilter <game> [#channel]"
    category = "Games"

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if not args or str(args[0]).lower() == "list":
            games_str = ", ".join(f"`{g}`" for g in AVAILABLE_GAMES)
            lines = [f"**Available games:** {games_str}"]
            if ctx.guild:
                filters = get_guild_filters(ctx.guild.id)
                if filters:
                    lines.append("\n**Channel Filters:**")
                    for game_name, ch_ids in filters.items():
                        ch_mentions = ", ".join(f"<#{cid}>" for cid in ch_ids)
                        lines.append(f"- `{game_name}`: {ch_mentions}")
                else:
                    lines.append("\nNo channel filters set (all channels allowed).")
            await ctx.reply(embed=build_embed("Games & Channel Filters", "\n".join(lines)), mention_author=False)
            return

        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        if not is_rank_admin(ctx.author):
            await ctx.reply("Manage Server or Administrator permission required.", mention_author=False)
            return

        sub = str(args[0]).lower()
        if sub in ("filter", "unfilter") and len(args) >= 2:
            game = str(args[1]).lower()
            if game not in AVAILABLE_GAMES:
                await ctx.reply(
                    f"Unknown game `{game}`. Available: {', '.join(AVAILABLE_GAMES)}",
                    mention_author=False,
                )
                return
            target = ctx.message.channel_mentions[0] if ctx.message.channel_mentions else ctx.channel
            if sub == "filter":
                add_channel_filter(ctx.guild.id, game, target.id)
                await ctx.reply(
                    embed=build_embed("Channel Filter Updated", f"Allowed `{game}` commands in {target.mention}."),
                    mention_author=False,
                )
            else:
                removed = remove_channel_filter(ctx.guild.id, game, target.id)
                msg = f"Removed {target.mention} from `{game}` filter." if removed else f"{target.mention} was not in `{game}` filter."
                await ctx.reply(embed=build_embed("Channel Filter Updated", msg), mention_author=False)
            return

        await ctx.reply(embed=build_embed("Games Usage", f"`{self.usage}`"), mention_author=False)
