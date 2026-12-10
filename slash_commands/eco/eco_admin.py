import discord
from discord import app_commands

from eco.ledger import EconomyError
from eco.service import get_eco_ledger
from helper import build_embed
from rank.rankcmd import is_rank_admin
from slash import BaseSlashCommand


class EcoAdminSlashGroup(BaseSlashCommand):
    name = "eco_admin"
    description = "Admin controls to give, take, or reset a member's ArchCoins."
    category = "Economy Admin"
    admin_only = True

    def build_command(self) -> app_commands.Group:
        bot = self.bot
        logger = self.logger
        group = app_commands.Group(
            name=self.name,
            description=self.description,
            default_permissions=discord.Permissions(manage_guild=True),
        )

        async def _ensure_admin(interaction: discord.Interaction) -> bool:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return False
            if not is_rank_admin(interaction.user):
                await interaction.response.send_message(
                    embed=build_embed("Permission Denied", "Manage Server or Administrator permission is required."),
                    ephemeral=True,
                )
                return False
            return True

        @group.command(name="give", description="Add ArchCoins to a member's wallet.")
        @app_commands.describe(member="Target member", amount="Positive AC amount")
        async def give_sub(
            interaction: discord.Interaction,
            member: discord.Member,
            amount: app_commands.Range[int, 1, 1000000000],
        ) -> None:
            if not await _ensure_admin(interaction):
                return
            if member.bot:
                await interaction.response.send_message(
                    embed=build_embed("Invalid Member", "Cannot modify a bot account."),
                    ephemeral=True,
                )
                return
            ledger = get_eco_ledger(bot)
            acc = ledger.credit(
                interaction.guild.id,
                member.id,
                amount,
                "admin_give",
                note=f"by:{interaction.user.id}",
            )
            logger.info("Admin %s gave %d AC to %s", interaction.user.id, amount, member.id)
            await interaction.response.send_message(
                embed=build_embed(
                    "ArchCoins Added",
                    f"Added {amount} AC to {member.mention}.",
                    fields=[("Wallet", f"{acc['wallet']} AC", True), ("Bank", f"{acc['bank']} AC", True)],
                )
            )

        @group.command(name="take", description="Remove ArchCoins from a member's wallet.")
        @app_commands.describe(member="Target member", amount="Positive AC amount")
        async def take_sub(
            interaction: discord.Interaction,
            member: discord.Member,
            amount: app_commands.Range[int, 1, 1000000000],
        ) -> None:
            if not await _ensure_admin(interaction):
                return
            ledger = get_eco_ledger(bot)
            try:
                acc = ledger.debit(
                    interaction.guild.id,
                    member.id,
                    amount,
                    "admin_take",
                    note=f"by:{interaction.user.id}",
                )
            except EconomyError as exc:
                await interaction.response.send_message(
                    embed=build_embed("Operation Failed", str(exc)),
                    ephemeral=True,
                )
                return
            logger.info("Admin %s took %d AC from %s", interaction.user.id, amount, member.id)
            await interaction.response.send_message(
                embed=build_embed(
                    "ArchCoins Removed",
                    f"Removed {amount} AC from {member.mention}.",
                    fields=[("Wallet", f"{acc['wallet']} AC", True), ("Bank", f"{acc['bank']} AC", True)],
                )
            )

        @group.command(name="reset", description="Reset a member's wallet and bank to 0.")
        @app_commands.describe(member="Target member")
        async def reset_sub(interaction: discord.Interaction, member: discord.Member) -> None:
            if not await _ensure_admin(interaction):
                return
            ledger = get_eco_ledger(bot)
            ledger.reset_account(interaction.guild.id, member.id, note=f"by:{interaction.user.id}")
            logger.info("Admin %s reset economy account for %s", interaction.user.id, member.id)
            await interaction.response.send_message(
                embed=build_embed("Account Reset", f"Reset wallet and bank for {member.mention} to 0.")
            )

        return group
