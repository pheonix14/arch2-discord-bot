import io
import os
from typing import Any, Dict

from PIL import Image, ImageDraw, ImageOps

from profile.card import BG_TINTS, FONT_MAP, _load_font

PREVIEW_WIDTH = 720
PREVIEW_HEIGHT = 220


def render_shop_preview_png(item: Dict[str, Any], bg_path: str) -> io.BytesIO:
    """Render a PNG demo preview card for a shop font, background, or secret item."""
    category = item.get("category", "general")
    item_id = item.get("item_id", "")
    name = item.get("name", "Item")
    price = int(item.get("price", 0))

    if category == "secret":
        canvas = Image.new("RGBA", (PREVIEW_WIDTH, PREVIEW_HEIGHT), (16, 18, 26, 255))
        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle(
            (16, 16, PREVIEW_WIDTH - 16, PREVIEW_HEIGHT - 16),
            radius=20,
            fill=(24, 26, 38, 255),
            outline=(237, 66, 69, 200),
            width=2,
        )
        title_font = _load_font(FONT_MAP["default"][0], 34)
        sub_font = _load_font(FONT_MAP["default"][1], 20)
        small_font = _load_font(FONT_MAP["font_mono"][1], 16)

        draw.rounded_rectangle((42, 46, 162, 166), radius=18, fill=(36, 39, 56, 255), outline=(237, 66, 69, 180), width=2)
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        ripper_icon = os.path.join(base_dir, "assets", "john_the_ripper.png")
        subtitle = f"ID: {item_id}   |   Mystery Element (Pending Reveal)"
        if item_id == "secret_1" and os.path.exists(ripper_icon):
            draw.rounded_rectangle(
                (42, 46, 162, 166),
                radius=18,
                fill=(248, 249, 252, 255),
                outline=(237, 66, 69, 220),
                width=2,
            )
            icon_img = ImageOps.contain(
                Image.open(ripper_icon).convert("RGBA"),
                (104, 104),
                method=Image.Resampling.LANCZOS,
            )
            ix = 42 + (120 - icon_img.width) // 2
            iy = 46 + (120 - icon_img.height) // 2
            canvas.paste(icon_img, (ix, iy), icon_img)
            subtitle = f"ID: {item_id}   |   Unlocks: rip @username (5-10% @ 40%)"
        else:
            q_font = _load_font(FONT_MAP["default"][0], 64)
            draw.text((86, 70), "?", font=q_font, fill=(237, 66, 69, 255))

        draw.text((196, 54), name.upper(), font=title_font, fill=(255, 255, 255, 255))
        draw.text((196, 102), f"Price: {price} AC   |   Limit: 1 per user", font=sub_font, fill=(210, 214, 226, 255))
        draw.text((196, 138), subtitle, font=small_font, fill=(150, 158, 178, 255))
    else:
        if os.path.exists(bg_path):
            bg = Image.open(bg_path).convert("RGBA")
            canvas = ImageOps.fit(bg, (PREVIEW_WIDTH, PREVIEW_HEIGHT), method=Image.Resampling.LANCZOS)
        else:
            canvas = Image.new("RGBA", (PREVIEW_WIDTH, PREVIEW_HEIGHT), (24, 26, 34, 255))

        bg_key = item_id if category == "background" else "default"
        tint = BG_TINTS.get(bg_key, BG_TINTS["default"])
        canvas = Image.alpha_composite(canvas, Image.new("RGBA", (PREVIEW_WIDTH, PREVIEW_HEIGHT), tint))

        panel = Image.new("RGBA", (PREVIEW_WIDTH, PREVIEW_HEIGHT), (0, 0, 0, 0))
        panel_draw = ImageDraw.Draw(panel)
        panel_draw.rounded_rectangle(
            (18, 18, PREVIEW_WIDTH - 18, PREVIEW_HEIGHT - 18),
            radius=20,
            fill=(14, 16, 22, 190),
            outline=(255, 255, 255, 65),
            width=2,
        )
        canvas = Image.alpha_composite(canvas, panel)

        font_key = item_id if category == "font" else "default"
        bold_path, reg_path = FONT_MAP.get(font_key, FONT_MAP["default"])
        title_font = _load_font(bold_path, 32)
        sub_font = _load_font(reg_path, 19)
        badge_font = _load_font(bold_path, 18)

        draw = ImageDraw.Draw(canvas)
        draw.ellipse((46, 52, 162, 168), fill=(52, 60, 82, 255), outline=(255, 255, 255, 220), width=3)
        av_font = _load_font(bold_path, 46)
        draw.text((88, 82), "A", font=av_font, fill=(255, 255, 255, 255))

        draw.text((190, 48), "Sample Name", font=title_font, fill=(255, 255, 255, 255))
        draw.text((190, 94), f"Demo: {name} ({category.title()})", font=sub_font, fill=(130, 210, 255, 255))
        draw.text((190, 128), f"Level 5   |   {price} AC", font=badge_font, fill=(220, 226, 238, 255))
        draw.rounded_rectangle((190, 164, 668, 180), radius=8, fill=(48, 52, 68, 230))
        draw.rounded_rectangle((190, 164, 480, 180), radius=8, fill=(88, 175, 255, 255))

    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    buf.seek(0)
    return buf
