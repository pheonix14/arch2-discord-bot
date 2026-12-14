from typing import Any, Optional

import discord

from helper import build_embed
from pogo_link.store import PogoStore
from pogo_link.watcher import build_pogo_guide_embed
from rank.rankcmd import is_rank_admin


class _PogoRewardModal(discord.ui.Modal, title="Set Pogo Reward (ArchCoins)"):
    amount_input = discord.ui.TextInput(
        label="Reward Amount (AC)",
        placeholder="e.g. 250",
        min_length=1,
        max_length=7,
    )

    def __init__(self, view: "PogoSetupView") -> None:
        super().__init__()
        self.setup_view = view

    async def on_submit(self, interaction: discord.Interaction) -> None:
        raw = str(self.amount_input.value).strip()
        try:
            amount = int(raw)
            if amount <= 0 or amount > 1_000_000:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                embed=build_embed("Invalid Amount", "Enter a whole number between 1 and 1,000,000."),
                ephemeral=True,
            )
            return
        self.setup_view.store.set_reward_amount(self.setup_view.guild.id, amount)
        await self.setup_view.refresh_message(interaction)


class _PogoBotIdModal(discord.ui.Modal, title="Set PogoBot User ID"):
    bot_id_input = discord.ui.TextInput(
        label="PogoBot Discord User ID or 'auto'",
        placeholder="Numeric Discord ID or auto",
        min_length=1,
        max_length=32,
    )

    def __init__(self, view: "PogoSetupView") -> None:
        super().__init__()
        self.setup_view = view

    async def on_submit(self, interaction: discord.Interaction) -> None:
        raw = str(self.bot_id_input.value).strip()
        if raw.lower() == "auto":
            self.setup_view.store.set_pogo_bot_id(self.setup_view.guild.id, None)
        else:
            try:
                bot_id = int(raw)
                if bot_id <= 0:
                    raise ValueError
            except ValueError:
                await interaction.response.send_message(
                    embed=build_embed("Invalid Bot ID", "Provide a numeric bot user ID or `auto`."),
                    ephemeral=True,
                )
                return
            self.setup_view.store.set_pogo_bot_id(self.setup_view.guild.id, bot_id)
        await self.setup_view.refresh_message(interaction)


class PogoSetupView(discord.ui.View):
    """Real-time interactive setup panel for PogoBot congratulations & mediation."""

    def __init__(
        self,
        bot: Any,
        guild: discord.Guild,
        store: PogoStore,
        prefix: str,
    ) -> None:
        super().__init__(timeout=180.0)
        self.bot = bot
        self.guild = guild
        self.store = store
        self.prefix = prefix
        self._sync_styles()

    def _sync_styles(self) -> None:
        settings = self.store.get_settings(self.guild.id)
        self.toggle_enabled.label = "Enabled: ON" if settings["enabled"] else "Enabled: OFF"
        self.toggle_enabled.style = (
            discord.ButtonStyle.success if settings["enabled"] else discord.ButtonStyle.secondary
        )
        announce_on = settings.get("announce", True)
        self.toggle_announce.label = "Announce: ON" if announce_on else "Announce: OFF"
        self.toggle_announce.style = (
            discord.ButtonStyle.success if announce_on else discord.ButtonStyle.secondary
        )

    def build_embed(self, viewer_id: Optional[int] = None) -> discord.Embed:
        settings = self.store.get_settings(self.guild.id)
        user_link = (
            self.store.get_user_link(self.guild.id, viewer_id) if viewer_id is not None else None
        )
        link_count = len(self.store.list_user_links(self.guild.id))
        return build_pogo_guide_embed(
            self.guild,
            settings,
            self.prefix,
            user_link=user_link,
            link_count=link_count,
            is_admin=True,
        )

    async def refresh_message(self, interaction: discord.Interaction) -> None:
        self._sync_styles()
        embed = self.build_embed(viewer_id=interaction.user.id)
        await interaction.response.edit_message(embed=embed, view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not is_rank_admin(interaction.user):
            await interaction.response.send_message(
                "Manage Server or Administrator permission is required to configure Pogo Link.",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(label="Enabled: ON", style=discord.ButtonStyle.success, row=0)
    async def toggle_enabled(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        current = self.store.get_settings(self.guild.id)
        self.store.set_enabled(self.guild.id, not current["enabled"])
        await self.refresh_message(interaction)

    @discord.ui.button(label="Announce: ON", style=discord.ButtonStyle.success, row=0)
    async def toggle_announce(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        current = self.store.get_settings(self.guild.id)
        self.store.set_announce(self.guild.id, not current.get("announce", True))
        await self.refresh_message(interaction)

    @discord.ui.button(label="Set Reward", style=discord.ButtonStyle.primary, row=0)
    async def set_reward_btn(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        await interaction.response.send_modal(_PogoRewardModal(self))

    @discord.ui.button(label="Set Bot ID", style=discord.ButtonStyle.primary, row=0)
    async def set_bot_btn(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        await interaction.response.send_modal(_PogoBotIdModal(self))

    @discord.ui.button(label="Auto-Detect PogoBot", style=discord.ButtonStyle.secondary, row=0)
    async def auto_detect_btn(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        self_id = self.bot.user.id if getattr(self.bot, "user", None) else None
        detected = None
        for member in getattr(self.guild, "members", []) or []:
            if not getattr(member, "bot", False) or member.id == self_id:
                continue
            name = str(getattr(member, "name", "")).lower()
            dname = str(getattr(member, "display_name", "")).lower()
            if "pogo" in name or "pogo" in dname:
                detected = member
                break
        if detected is None:
            await interaction.response.send_message(
                "Could not auto-detect a cached bot named `pogo`. Keep Bot Filter on `Auto` or click **Set Bot ID** to enter its ID.",
                ephemeral=True,
            )
            return
        self.store.set_pogo_bot_id(self.guild.id, detected.id)
        await self.refresh_message(interaction)

    @discord.ui.select(
        cls=discord.ui.ChannelSelect,
        placeholder="Select Congrats Announcement Channel...",
        channel_types=[discord.ChannelType.text],
        min_values=1,
        max_values=1,
        row=1,
    )
    async def channel_select(
        self, interaction: discord.Interaction, select: discord.ui.ChannelSelect
    ) -> None:
        chosen = select.values[0]
        self.store.set_announce_channel(self.guild.id, chosen.id)
        await self.refresh_message(interaction)

    @discord.ui.button(label="Use Same Channel", style=discord.ButtonStyle.secondary, row=2)
    async def same_channel_btn(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        self.store.set_announce_channel(self.guild.id, None)
        await self.refresh_message(interaction)

    @discord.ui.button(label="Refresh", style=discord.ButtonStyle.secondary, row=2)
    async def refresh_btn(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        await self.refresh_message(interaction)
