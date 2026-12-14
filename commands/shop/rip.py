from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from eco.service import get_eco_ledger
from helper import build_embed, get_active_prefix, resolve_member_or_fetch
from shop.john_the_ripper import get_rip_cooldown_seconds, handle_rip
from shop.service import get_shop_store


class RipCommand(BasePrefixCommand):
    name = "rip"
    description = "Use John the Ripper to steal 5-10% of a member's wallet AC (40% success)."
    usage = "rip @user"
    aliases = ["jtr", "ripper"]
    category = "Tools"
    allow_dm = True

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        prefix = get_active_prefix(self.bot, ctx.guild.id)
        if not args:
            await self.reply_embed(
                ctx,
                build_embed(
                    title="John the Ripper",
                    description=(
                        f"Usage: `{prefix}rip @username`\n"
                        f"Own **John the Ripper** (`800 AC` in `{prefix}shop`) "
                        "to attempt stealing **5%-10%** of a member's wallet AC (**40%** success rate)."
                    ),
                ),
            )
            return

        raw_target = " ".join(str(a) for a in args).strip()
        target = await resolve_member_or_fetch(
            ctx.guild,
            raw_target,
            mentions=getattr(getattr(ctx, "message", None), "mentions", ()),
            bot_id=getattr(getattr(self.bot, "user", None), "id", None),
        )

        if target is None:
            await self.reply_embed(
                ctx,
                build_embed(
                    title="Member Not Found",
                    description=f"Could not find member `{raw_target}`.",
                ),
            )
            return

        shop_store = get_shop_store(self.bot)
        eco_ledger = get_eco_ledger(self.bot)
        cooldown = get_rip_cooldown_seconds(self.bot)
        embed = handle_rip(
            shop_store=shop_store,
            eco_ledger=eco_ledger,
            guild_id=ctx.guild.id,
            thief=ctx.author,
            target=target,
            cooldown_seconds=cooldown,
            prefix=prefix,
        )
        await self.reply_embed(ctx, embed)
