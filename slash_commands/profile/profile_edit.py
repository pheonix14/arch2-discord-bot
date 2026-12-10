import discord
from discord import app_commands

from profile.service import (
    handle_equip_style,
    handle_set_bio,
    handle_set_nickname,
    handle_toggle_coin_hide,
)
from slash import BaseSlashCommand


class ProfileEditSlashGroup(BaseSlashCommand):
    name = "profile_edit"
    description = "Customize your Archy 2 profile while keeping your original name."
    category = "Profile"

    def build_command(self) -> app_commands.Group:
        bot = self.bot
        group = app_commands.Group(name=self.name, description=self.description)

        @group.command(name="nickname", description="Set a custom nickname (original name is preserved).")
        @app_commands.describe(name="Custom display nickname (max 32 chars)")
        async def nickname_sub(interaction: discord.Interaction, name: str) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            embed = handle_set_nickname(bot, interaction.guild.id, interaction.user, name)
            await interaction.response.send_message(embed=embed)

        @group.command(name="clear_nickname", description="Clear your custom nickname.")
        async def clear_nickname_sub(interaction: discord.Interaction) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            embed = handle_set_nickname(bot, interaction.guild.id, interaction.user, None)
            await interaction.response.send_message(embed=embed)

        @group.command(name="bio", description="Set your profile bio (max 200 chars).")
        @app_commands.describe(text="Profile bio text")
        async def bio_sub(interaction: discord.Interaction, text: str) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            embed = handle_set_bio(bot, interaction.guild.id, interaction.user, text)
            await interaction.response.send_message(embed=embed)

        @group.command(name="equip", description="Equip an owned font or background on your profile card.")
        @app_commands.describe(item="Owned item ID or name (e.g. font_mono, bg_obsidian, or 'default')")
        async def equip_sub(interaction: discord.Interaction, item: str) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            embed = handle_equip_style(bot, interaction.guild.id, interaction.user, item)
            await interaction.response.send_message(embed=embed)

        @group.command(name="coin_hide", description="Toggle hiding ArchCoins on your profile card.")
        async def coin_hide_sub(interaction: discord.Interaction) -> None:
            if interaction.guild is None:
                await interaction.response.send_message(
                    "This command can only be used inside a server.",
                    ephemeral=True,
                )
                return
            embed = handle_toggle_coin_hide(bot, interaction.guild.id, interaction.user)
            await interaction.response.send_message(embed=embed, ephemeral=True)

        return group
