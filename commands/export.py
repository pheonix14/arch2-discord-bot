from typing import Any

from discord.ext import commands

from command import BasePrefixCommand
from helper import build_embed, is_guild_admin
from storage.sync import StorageSyncError, export_csv, export_json, sync_supabase


class ExportCommand(BasePrefixCommand):
    name = "export"
    description = "Admin: Export or sync guild data to CSV, JSON, or Supabase."
    usage = "export <csv | json | supabase | all>"
    category = "Admin"
    admin_only = True
    allow_dm = False

    async def execute(self, ctx: commands.Context, *args: Any) -> None:
        if ctx.guild is None:
            await ctx.reply("This command can only be used inside a server.", mention_author=False)
            return

        if not is_guild_admin(ctx.author):
            await ctx.reply(
                embed=build_embed("Permission Denied", "Manage Server or Administrator permission is required."),
                mention_author=False,
            )
            return

        target = str(args[0]).lower() if args else "json"
        if target not in ("csv", "json", "supabase", "all"):
            await ctx.reply(embed=build_embed("Usage", f"`{self.usage}`"), mention_author=False)
            return

        results = []
        if target in ("csv", "all"):
            files = export_csv(self.bot, ctx.guild.id)
            results.append(("CSV", f"Exported {len(files)} file(s)", False))

        if target in ("json", "all"):
            path = export_json(self.bot, ctx.guild.id)
            results.append(("JSON", f"Exported snapshot: `{path}`", False))

        if target in ("supabase", "all"):
            try:
                counts = await sync_supabase(self.bot, ctx.guild.id)
                summary = ", ".join(f"{t}: {n}" for t, n in counts.items())
                results.append(("Supabase", f"Synced ({summary})", False))
            except StorageSyncError as exc:
                results.append(("Supabase", str(exc), False))

        await ctx.reply(
            embed=build_embed(
                title="Data Export / Sync",
                description=f"Completed target `{target}` for {ctx.guild.name}.",
                fields=results,
            ),
            mention_author=False,
        )
