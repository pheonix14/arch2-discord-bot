import io
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

LIGHT_SQUARE = (238, 238, 210)
DARK_SQUARE = (118, 150, 86)
HIGHLIGHT_LIGHT = (246, 246, 105)
HIGHLIGHT_DARK = (186, 202, 43)
CHECK_COLOR = (235, 97, 80)
SELECTED_LIGHT = (130, 195, 235)
SELECTED_DARK = (90, 155, 200)
TARGET_DOT_COLOR = (40, 90, 130)
BORDER_COLOR = (49, 46, 43)
COORD_COLOR = (220, 220, 220)

UNICODE_PIECES = {
    "P": "\u2659",
    "N": "\u2658",
    "B": "\u2657",
    "R": "\u2656",
    "Q": "\u2655",
    "K": "\u2654",
    "p": "\u265f",
    "n": "\u265e",
    "b": "\u265d",
    "r": "\u265c",
    "q": "\u265b",
    "k": "\u265a",
}


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for font_name in ("seguisym.ttf", "DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(font_name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def render_board_png(
    board,
    perspective_black: bool = False,
    last_move_squares: Optional[tuple[int, int]] = None,
    check_square: Optional[int] = None,
    selected_square: Optional[int] = None,
    target_squares: Optional[set[int]] = None,
) -> io.BytesIO:
    """Render a python-chess Board to a PNG BytesIO buffer."""
    sq_size = 64
    margin = 24
    board_px = sq_size * 8
    total_px = board_px + margin * 2

    img = Image.new("RGB", (total_px, total_px), BORDER_COLOR)
    draw = ImageDraw.Draw(img)

    piece_font = _load_font(44)
    coord_font = _load_font(14)

    files = "hgfedcba" if perspective_black else "abcdefgh"
    ranks = "12345678" if perspective_black else "87654321"

    for row in range(8):
        for col in range(8):
            file_idx = (7 - col) if perspective_black else col
            rank_idx = row if perspective_black else (7 - row)
            sq_idx = rank_idx * 8 + file_idx

            is_light = (file_idx + rank_idx) % 2 == 1
            color = LIGHT_SQUARE if is_light else DARK_SQUARE

            if last_move_squares and sq_idx in last_move_squares:
                color = HIGHLIGHT_LIGHT if is_light else HIGHLIGHT_DARK
            if selected_square is not None and sq_idx == selected_square:
                color = SELECTED_LIGHT if is_light else SELECTED_DARK
            if check_square is not None and sq_idx == check_square:
                color = CHECK_COLOR

            x0 = margin + col * sq_size
            y0 = margin + row * sq_size
            draw.rectangle([x0, y0, x0 + sq_size, y0 + sq_size], fill=color)

            piece = board.piece_at(sq_idx)
            if target_squares and sq_idx in target_squares:
                cx = x0 + sq_size / 2
                cy = y0 + sq_size / 2
                if piece is None:
                    r = 10
                    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=TARGET_DOT_COLOR)
                else:
                    r = sq_size / 2 - 4
                    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=TARGET_DOT_COLOR, width=4)
            if piece is not None:
                symbol = UNICODE_PIECES.get(piece.symbol(), piece.symbol())
                fill = (255, 255, 255) if piece.color else (20, 20, 20)
                outline = (20, 20, 20) if piece.color else (240, 240, 240)
                bbox = draw.textbbox((0, 0), symbol, font=piece_font)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
                tx = x0 + (sq_size - tw) / 2 - bbox[0]
                ty = y0 + (sq_size - th) / 2 - bbox[1]
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    draw.text((tx + dx, ty + dy), symbol, font=piece_font, fill=outline)
                draw.text((tx, ty), symbol, font=piece_font, fill=fill)

    for i in range(8):
        f_char = files[i]
        r_char = ranks[i]
        fx = margin + i * sq_size + sq_size / 2 - 4
        draw.text((fx, total_px - margin + 4), f_char, font=coord_font, fill=COORD_COLOR)
        draw.text((fx, 4), f_char, font=coord_font, fill=COORD_COLOR)
        ry = margin + i * sq_size + sq_size / 2 - 7
        draw.text((7, ry), r_char, font=coord_font, fill=COORD_COLOR)
        draw.text((total_px - margin + 7, ry), r_char, font=coord_font, fill=COORD_COLOR)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf
