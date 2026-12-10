import os

import discord
from discord.ext import commands

from eco.ledger import EcoLedger, EconomyError
from helper import build_embed
from shop.store import ShopError, ShopStore


def get_shop_store(bot: commands.Bot) -> ShopStore:
    """Return the shared ShopStore attached to the bot, initializing if needed."""
    store = getattr(bot, "shop_store", None)
    if store is not None:
        return store

    engine = getattr(bot, "engine", None)
    base_dir = getattr(engine, "base_dir", os.getcwd())
    config = getattr(engine, "config", {})
    rel_db = config.get("shop_db_path", "data/shop.db")
    db_path = os.path.join(base_dir, rel_db)

    store = ShopStore(db_path)
    bot.shop_store = store
    return store


def build_shop_embed(shop_store: ShopStore, guild: discord.Guild, prefix: str) -> discord.Embed:
    items = shop_store.list_items(only_enabled=True)
    if not items:
        return build_embed(
            title="Shop",
            description="No items are currently available in the shop.",
        )

    fields = [
        (
            f"{item['name']} (`{item['item_id']}`) - {item['price']} AC",
            item["description"],
            False,
        )
        for item in items
    ]
    return build_embed(
        title="Archy Shop",
        description=f"Use `{prefix}buy <item_id> [qty]` or `/buy <item_id> [qty]` to purchase.",
        fields=fields,
        footer=f"Server: {guild.name}",
    )


def handle_buy(
    shop_store: ShopStore,
    eco_ledger: EcoLedger,
    guild_id: int,
    user: discord.abc.User,
    item_query: str,
    quantity: int = 1,
) -> discord.Embed:
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0 or quantity > 100:
        return build_embed(
            title="Purchase Failed",
            description="Quantity must be a whole number between 1 and 100.",
        )

    item = shop_store.get_item(item_query)
    if item is None or not item["enabled"]:
        return build_embed(
            title="Item Not Found",
            description=f"No available shop item matched `{item_query}`.",
        )

    max_qty = int(item.get("max_quantity", 0))
    if max_qty > 0:
        current_qty = shop_store.get_item_quantity(guild_id, user.id, item["item_id"])
        if current_qty + quantity > max_qty:
            return build_embed(
                title="Purchase Limit Reached",
                description=f"You can only own {max_qty} of **{item['name']}** (`{item['item_id']}`).",
            )

    total_cost = item["price"] * quantity
    try:
        acc = eco_ledger.debit(
            guild_id=guild_id,
            user_id=user.id,
            amount=total_cost,
            tx_type="shop_buy",
            note=f"{item['item_id']}x{quantity}",
        )
    except EconomyError as exc:
        return build_embed(title="Purchase Failed", description=str(exc))

    try:
        new_qty = shop_store.add_inventory(guild_id, user.id, item["item_id"], quantity)
    except (ShopError, Exception) as exc:
        # Refund atomically if inventory write fails
        eco_ledger.credit(
            guild_id=guild_id,
            user_id=user.id,
            amount=total_cost,
            tx_type="shop_refund",
            note=f"refund:{item['item_id']}x{quantity}",
        )
        return build_embed(title="Purchase Failed", description=f"Purchase rolled back: {exc}")

    return build_embed(
        title="Purchase Complete",
        description=f"{user.mention} bought {quantity}x **{item['name']}** for {total_cost} AC.",
        fields=[
            ("Owned", f"{new_qty}", True),
            ("Wallet Remaining", f"{acc['wallet']} AC", True),
        ],
    )


def build_inventory_embed(
    shop_store: ShopStore,
    guild: discord.Guild,
    target: discord.abc.User,
) -> discord.Embed:
    items = shop_store.get_inventory(guild.id, target.id)
    if not items:
        return build_embed(
            title=f"Inventory - {target.display_name}",
            description="No items owned yet.",
            footer=f"Server: {guild.name}",
        )
    lines = [f"**{name}** (`{item_id}`) x{qty}" for item_id, name, qty in items]
    return build_embed(
        title=f"Inventory - {target.display_name}",
        description="\n".join(lines),
        footer=f"Server: {guild.name}",
    )
