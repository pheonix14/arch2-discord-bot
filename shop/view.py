from typing import Any, Dict, List

import discord
from discord.ext import commands

from eco.service import get_eco_ledger
from helper import build_embed
from profile.service import handle_equip_style
from shop.service import get_shop_store, handle_buy


CATEGORY_LABELS = {
    "all": "All Items",
    "font": "Fonts",
    "background": "Backgrounds",
    "secret": "Secrets",
}


class ShopView(discord.ui.View):
    """Interactive paginated shop view with arrow keys, category buttons, Buy, and Equip."""

    def __init__(
        self,
        bot: commands.Bot,
        guild: discord.Guild,
        user_id: int,
        prefix: str,
        category: str = "all",
    ):
        super().__init__(timeout=120.0)
        self.bot = bot
        self.guild = guild
        self.user_id = user_id
        self.prefix = prefix
        self.category = category
        self.index = 0
        self.shop_store = get_shop_store(bot)
        self.eco_ledger = get_eco_ledger(bot)
        self.items: List[Dict[str, Any]] = []
        self._refresh_items()
        self._sync_button_states()

    def _refresh_items(self) -> None:
        self.items = self.shop_store.list_items(only_enabled=True, category=self.category)
        if not self.items:
            self.index = 0
        else:
            self.index = self.index % len(self.items)

    def _current_item(self) -> Dict[str, Any]:
        return self.items[self.index]

    def _sync_button_states(self) -> None:
        has_items = len(self.items) > 0
        many_items = len(self.items) > 1
        self.prev_btn.disabled = not many_items
        self.next_btn.disabled = not many_items
        self.buy_btn.disabled = not has_items

        if has_items:
            item = self._current_item()
            is_style = item["category"] in ("font", "background")
            owned_qty = self.shop_store.get_item_quantity(
                self.guild.id, self.user_id, item["item_id"]
            )
            max_qty = int(item.get("max_quantity", 0))
            at_limit = max_qty > 0 and owned_qty >= max_qty
            self.buy_btn.disabled = at_limit
            self.equip_btn.disabled = not (is_style and owned_qty > 0)
        else:
            self.buy_btn.disabled = True
            self.equip_btn.disabled = True

        self.cat_all_btn.style = (
            discord.ButtonStyle.primary if self.category == "all" else discord.ButtonStyle.secondary
        )
        self.cat_font_btn.style = (
            discord.ButtonStyle.primary if self.category == "font" else discord.ButtonStyle.secondary
        )
        self.cat_bg_btn.style = (
            discord.ButtonStyle.primary if self.category == "background" else discord.ButtonStyle.secondary
        )
        self.cat_secret_btn.style = (
            discord.ButtonStyle.primary if self.category == "secret" else discord.ButtonStyle.secondary
        )

    def build_current_embed(self) -> discord.Embed:
        self._refresh_items()
        self._sync_button_states()
        wallet = self.eco_ledger.get_account(self.guild.id, self.user_id)["wallet"]
        cat_label = CATEGORY_LABELS.get(self.category, "Shop")

        if not self.items:
            return build_embed(
                title=f"Archy Shop - {cat_label}",
                description="No items available in this category.",
                footer=f"Wallet: {wallet} AC",
            )

        item = self._current_item()
        owned = self.shop_store.get_item_quantity(self.guild.id, self.user_id, item["item_id"])
        return build_embed(
            title=f"Archy Shop - {cat_label}",
            description=f"**{item['name']}** (`{item['item_id']}`)\n{item['description']}",
            fields=[
                ("Price", f"{item['price']} AC", True),
                ("Category", item["category"].title(), True),
                ("Owned", f"{owned}", True),
                ("Your Wallet", f"{wallet} AC", True),
            ],
            footer=f"Item {self.index + 1} of {len(self.items)} | Use < and > to browse",
        )

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                f"This shop session belongs to another user. Run `{self.prefix}shop` or `/shop` to open your own.",
                ephemeral=True,
            )
            return False
        return True

    async def on_timeout(self) -> None:
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True

    async def on_error(
        self,
        interaction: discord.Interaction,
        error: Exception,
        item: discord.ui.Item[Any],
    ) -> None:
        self.bot.engine.logger.error("ShopView interaction error: %s", error)
        if not interaction.response.is_done():
            await interaction.response.send_message(
                f"Shop action failed: {error}",
                ephemeral=True,
            )

    @discord.ui.button(label="All", style=discord.ButtonStyle.primary, row=0)
    async def cat_all_btn(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        self.category = "all"
        self.index = 0
        await interaction.response.edit_message(embed=self.build_current_embed(), view=self)

    @discord.ui.button(label="Fonts", style=discord.ButtonStyle.secondary, row=0)
    async def cat_font_btn(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        self.category = "font"
        self.index = 0
        await interaction.response.edit_message(embed=self.build_current_embed(), view=self)

    @discord.ui.button(label="Backgrounds", style=discord.ButtonStyle.secondary, row=0)
    async def cat_bg_btn(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        self.category = "background"
        self.index = 0
        await interaction.response.edit_message(embed=self.build_current_embed(), view=self)

    @discord.ui.button(label="Secrets", style=discord.ButtonStyle.secondary, row=0)
    async def cat_secret_btn(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        self.category = "secret"
        self.index = 0
        await interaction.response.edit_message(embed=self.build_current_embed(), view=self)

    @discord.ui.button(label="<", style=discord.ButtonStyle.secondary, row=1)
    async def prev_btn(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        if self.items:
            self.index = (self.index - 1) % len(self.items)
        await interaction.response.edit_message(embed=self.build_current_embed(), view=self)

    @discord.ui.button(label=">", style=discord.ButtonStyle.secondary, row=1)
    async def next_btn(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        if self.items:
            self.index = (self.index + 1) % len(self.items)
        await interaction.response.edit_message(embed=self.build_current_embed(), view=self)

    @discord.ui.button(label="Buy", style=discord.ButtonStyle.success, row=1)
    async def buy_btn(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        if not self.items:
            await interaction.response.send_message("No item selected.", ephemeral=True)
            return
        item = self._current_item()
        result_embed = handle_buy(
            shop_store=self.shop_store,
            eco_ledger=self.eco_ledger,
            guild_id=self.guild.id,
            user=interaction.user,
            item_query=item["item_id"],
            quantity=1,
        )
        await interaction.response.edit_message(embed=self.build_current_embed(), view=self)
        await interaction.followup.send(embed=result_embed, ephemeral=True)

    @discord.ui.button(label="Equip", style=discord.ButtonStyle.primary, row=1)
    async def equip_btn(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        if not self.items:
            await interaction.response.send_message("No item selected.", ephemeral=True)
            return
        item = self._current_item()
        result_embed = handle_equip_style(
            bot=self.bot,
            guild_id=self.guild.id,
            user=interaction.user,
            item_query=item["item_id"],
        )
        await interaction.response.send_message(embed=result_embed, ephemeral=True)
