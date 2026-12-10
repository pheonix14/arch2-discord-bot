from typing import Literal

import discord
from discord import app_commands

from helper import build_embed, is_guild_admin
from slash import BaseSlashCommand
from storage.sync import StorageSyncError, export_csv, export_json, sync_supabase


class ExportSlashCommand(BaseSlashCommand):
    name = "export"
    description = "Admin: Export or sync guild data to CSV, JSON, or Supabase."
    category = "Admin"
    admin_only = True

    def build_command(self) -> app_commands.Command:
        bot = self.bot

        @app_commands.command(name=self.name, description=self.description)
        @app_commands.default_permissions(manage_guild=True)
        @app_commands.describe(target="Export or sync target")
        async def export_callback(
            interaction: discord.Interaction,
            target: Literal["csv", "json", "supabase", "all"] = "json",
        ) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            if not is_guild_admin(interaction.user):
                await interaction.response.send_message(
                    embed=build_embed("Permission Denied", "Manage Server or Administrator permission is required."),
                    ephemeral=True,
                )
                return

            await interaction.response.defer(ephemeral=True)
            results = []
            if target in ("csv", "all"):
                files = export_csv(bot, interaction.guild.id)
                results.append(("CSV", f"Exported {len(files)} file(s)", False))

            if target in ("json", "all"):
                path = export_json(bot, interaction.guild.id)
                results.append(("JSON", f"Exported snapshot: `{path}`", False))

            if target in ("supabase", "all"):
                try:
                    counts = await sync_supabase(bot, interaction.guild.id)
                    summary = ", ".join(f"{t}: {n}" for t, n in counts.items())
                    results.append(("Supabase", f"Synced ({summary})", False))
                except StorageSyncError as exc:
                    results.append(("Supabase", str(exc), False))

            await interaction.followup.send(
                embed=build_embed(
                    title="Data Export / Sync",
                    description=f"Completed target `{target}` for {interaction.guild.name}.",
                    fields=results,
                ),
                ephemeral=True,
            )

        return export_callback
