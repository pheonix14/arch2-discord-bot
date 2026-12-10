import io
import os
from typing import Optional, Tuple

import discord
from PIL import Image, ImageDraw, ImageFont, ImageOps


CARD_WIDTH = 800
CARD_HEIGHT = 280

FONT_MAP = {
    "default": (
        "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
        "/usr/share/fonts/truetype/ubuntu/Ubuntu-R.ttf",
    ),
    "font_mono": (
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ),
    "font_serif": (
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    ),
    "font_cyber": (
        "/usr/share/fonts/truetype/ubuntu/Ubuntu-C.ttf",
        "/usr/share/fonts/truetype/ubuntu/Ubuntu-C.ttf",
    ),
}

BG_TINTS: dict[str, Tuple[int, int, int, int]] = {
    "default": (14, 16, 22, 90),
    "bg_obsidian": (12, 13, 18, 135),
    "bg_midnight": (18, 30, 56, 125),
    "bg_emerald": (14, 48, 34, 125),
}


def _load_font(path: str, size: int) -> ImageFont.ImageFont:
    if os.path.exists(path):
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            pass
    fallback = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    if os.path.exists(fallback):
        try:
            return ImageFont.truetype(fallback, size=size)
        except Exception:
            pass
    return ImageFont.load_default()


def _truncate_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> str:
    if draw.textlength(text, font=font) <= max_width:
        return text
    trimmed = text
    while len(trimmed) > 1 and draw.textlength(trimmed + "...", font=font) > max_width:
        trimmed = trimmed[:-1]
    return trimmed + "..."


async def fetch_avatar_bytes(user: discord.abc.User) -> Optional[bytes]:
    """Fetch user's avatar PNG/WEBP bytes cleanly without raising on transient errors."""
    try:
        return await user.display_avatar.replace(size=256).read()
    except Exception:
        return None


def _build_circular_avatar(
    avatar_bytes: Optional[bytes],
    display_name: str,
    size: int,
    font: ImageFont.ImageFont,
) -> Image.Image:
    avatar_img: Optional[Image.Image] = None
    if avatar_bytes:
        try:
            avatar_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
            avatar_img = ImageOps.fit(avatar_img, (size, size), method=Image.Resampling.LANCZOS)
        except Exception:
            avatar_img = None

    if avatar_img is None:
        avatar_img = Image.new("RGBA", (size, size), (45, 50, 66, 255))
        d = ImageDraw.Draw(avatar_img)
        initial = (display_name[:1] or "?").upper()
        bbox = d.textbbox((0, 0), initial, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        d.text(((size - tw) / 2, (size - th) / 2 - 4), initial, font=font, fill=(240, 244, 255, 255))

    mask = Image.new("L", (size * 2, size * 2), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.ellipse((0, 0, size * 2 - 1, size * 2 - 1), fill=255)
    mask = mask.resize((size, size), Image.Resampling.LANCZOS)

    result = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    result.paste(avatar_img, (0, 0), mask)
    return result


def render_profile_card_png(
    display_name: str,
    original_name: str,
    level: int,
    xp: int,
    prev_level_xp: int,
    next_level_xp: int,
    ac_total: int,
    coins_hidden: bool,
    font_id: str,
    background_id: str,
    avatar_bytes: Optional[bytes],
    bg_path: str,
) -> io.BytesIO:
    """Render a 800x280 PNG profile card with background, circular avatar, level, and AC."""
    if os.path.exists(bg_path):
        bg = Image.open(bg_path).convert("RGBA")
        canvas = ImageOps.fit(bg, (CARD_WIDTH, CARD_HEIGHT), method=Image.Resampling.LANCZOS)
    else:
        canvas = Image.new("RGBA", (CARD_WIDTH, CARD_HEIGHT), (24, 26, 34, 255))

    tint = BG_TINTS.get(background_id, BG_TINTS["default"])
    overlay = Image.new("RGBA", (CARD_WIDTH, CARD_HEIGHT), tint)
    canvas = Image.alpha_composite(canvas, overlay)

    panel = Image.new("RGBA", (CARD_WIDTH, CARD_HEIGHT), (0, 0, 0, 0))
    panel_draw = ImageDraw.Draw(panel)
    panel_draw.rounded_rectangle(
        (22, 22, CARD_WIDTH - 22, CARD_HEIGHT - 22),
        radius=22,
        fill=(14, 16, 22, 195),
        outline=(255, 255, 255, 55),
        width=2,
    )
    canvas = Image.alpha_composite(canvas, panel)

    bold_path, reg_path = FONT_MAP.get(font_id, FONT_MAP["default"])
    title_font = _load_font(bold_path, 34)
    sub_font = _load_font(reg_path, 18)
    stat_font = _load_font(bold_path, 22)
    small_font = _load_font(reg_path, 16)
    init_font = _load_font(bold_path, 54)

    avatar_size = 152
    avatar_x, avatar_y = 48, (CARD_HEIGHT - avatar_size) // 2
    draw = ImageDraw.Draw(canvas)
    draw.ellipse(
        (avatar_x - 4, avatar_y - 4, avatar_x + avatar_size + 4, avatar_y + avatar_size + 4),
        fill=(255, 255, 255, 220),
    )
    circle_avatar = _build_circular_avatar(avatar_bytes, display_name, avatar_size, init_font)
    canvas.paste(circle_avatar, (avatar_x, avatar_y), circle_avatar)

    draw = ImageDraw.Draw(canvas)
    text_x = 228
    max_text_w = CARD_WIDTH - text_x - 48

    shown_name = _truncate_text(draw, display_name, title_font, max_text_w)
    draw.text((text_x, 52), shown_name, font=title_font, fill=(255, 255, 255, 255))

    if display_name != original_name:
        handle_text = _truncate_text(draw, f"@{original_name}", sub_font, max_text_w)
        draw.text((text_x, 94), handle_text, font=sub_font, fill=(185, 192, 210, 255))
        stats_y = 132
    else:
        stats_y = 108

    draw.text((text_x, stats_y), f"Level {level}", font=stat_font, fill=(120, 210, 255, 255))

    if not coins_hidden:
        ac_text = f"{ac_total:,} AC"
        ac_w = draw.textlength(ac_text, font=stat_font)
        pill_x1 = CARD_WIDTH - 48 - int(ac_w) - 28
        pill_x2 = CARD_WIDTH - 48
        pill_y1 = stats_y - 4
        pill_y2 = stats_y + 30
        draw.rounded_rectangle(
            (pill_x1, pill_y1, pill_x2, pill_y2),
            radius=12,
            fill=(40, 165, 110, 225),
            outline=(150, 240, 195, 180),
            width=1,
        )
        draw.text((pill_x1 + 14, stats_y), ac_text, font=stat_font, fill=(255, 255, 255, 255))

    bar_x1 = text_x
    bar_x2 = CARD_WIDTH - 48
    bar_y1 = 190
    bar_y2 = 210
    draw.rounded_rectangle((bar_x1, bar_y1, bar_x2, bar_y2), radius=10, fill=(48, 52, 68, 230))

    span = max(1, next_level_xp - prev_level_xp)
    progress = min(1.0, max(0.0, (xp - prev_level_xp) / span))
    fill_w = max(16 if progress > 0 else 0, int((bar_x2 - bar_x1) * progress))
    if fill_w > 0:
        draw.rounded_rectangle(
            (bar_x1, bar_y1, bar_x1 + fill_w, bar_y2),
            radius=10,
            fill=(88, 175, 255, 255),
        )

    xp_label = f"XP: {xp:,} / {next_level_xp:,}"
    draw.text((bar_x1, 220), xp_label, font=small_font, fill=(210, 216, 230, 255))

    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    buf.seek(0)
    return buf
