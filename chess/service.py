import asyncio
import os
import random
import sys
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

import discord

from chess.board_render import render_board_png
from chess.ranks import record_chess_result
from chess.store import ChessStore
from helper import build_embed


def _import_python_chess():
    """Import site-packages python-chess without being shadowed by local chess/."""
    repo_root = os.path.normcase(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
    orig_path = list(sys.path)
    orig_mod = sys.modules.pop("chess", None)
    try:
        sys.path = [p for p in orig_path if os.path.normcase(os.path.abspath(p or ".")) != repo_root]
        import importlib

        return importlib.import_module("chess")
    finally:
        sys.path = orig_path
        if orig_mod is not None:
            sys.modules["chess"] = orig_mod


pychess = _import_python_chess()

MATERIAL_VALUES = {
    pychess.PAWN: 1,
    pychess.KNIGHT: 3,
    pychess.BISHOP: 3,
    pychess.ROOK: 5,
    pychess.QUEEN: 9,
}

TIME_LIMIT_PRESETS: list[tuple[str, str]] = [
    ("No Limit", "none"),
    ("3 Minutes", "3m"),
    ("5 Minutes", "5m"),
    ("10 Minutes", "10m"),
    ("15 Minutes", "15m"),
    ("30 Minutes", "30m"),
]


def parse_time_limit(raw: Optional[str]) -> Optional[int]:
    """Parse a match time limit string ('none', '5m', '10') into seconds, or None for unlimited."""
    if raw is None:
        return None
    cleaned = str(raw).strip().lower()
    if not cleaned or cleaned in ("none", "unlimited", "off", "0", "0m"):
        return None
    if cleaned.endswith("m"):
        cleaned = cleaned[:-1].strip()
    if not cleaned.isdigit():
        raise ValueError("Time limit must be `none` or minutes like `3m`, `5m`, `10m`, `15m`, `30m`.")
    minutes = int(cleaned)
    if minutes < 1 or minutes > 180:
        raise ValueError("Time limit must be between 1 and 180 minutes (or `none`).")
    return minutes * 60


def format_time_limit(seconds: Optional[int]) -> str:
    """Format a time limit duration in seconds into human-readable text."""
    if not seconds:
        return "No Time Limit"
    mins, secs = divmod(int(seconds), 60)
    if secs == 0:
        return f"{mins} min"
    return f"{mins}m {secs}s"


def calculate_material_score(board) -> tuple[int, int]:
    """Return (white_points, black_points) using standard chess piece values."""
    white_pts = 0
    black_pts = 0
    for piece in board.piece_map().values():
        val = MATERIAL_VALUES.get(piece.piece_type, 0)
        if piece.color == pychess.WHITE:
            white_pts += val
        else:
            black_pts += val
    return white_pts, black_pts


@dataclass
class ChessGame:
    game_id: str
    white_id: int
    black_id: int
    board: object = field(default_factory=pychess.Board)
    moves: list[str] = field(default_factory=list)
    guild_channel_id: Optional[int] = None
    draw_offer_by: Optional[int] = None
    finished: bool = False
    is_ai: bool = False
    ai_difficulty: str = "medium"
    time_limit_seconds: Optional[int] = None
    started_at: Optional[float] = None
    ends_at: Optional[float] = None
    pending_from: dict[int, int] = field(default_factory=dict)
    last_dm_messages: dict[int, tuple[int, int]] = field(default_factory=dict)
    timer_task: Optional[asyncio.Task] = field(default=None, repr=False, compare=False)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False, compare=False)

    def is_player(self, user_id: int) -> bool:
        return user_id in (self.white_id, self.black_id)

    def current_turn_id(self) -> int:
        return self.white_id if self.board.turn == pychess.WHITE else self.black_id

    def opponent_id(self, user_id: int) -> int:
        return self.black_id if user_id == self.white_id else self.white_id

    def last_move_squares(self) -> Optional[tuple[int, int]]:
        if not self.board.move_stack:
            return None
        last = self.board.peek()
        return (last.from_square, last.to_square)

    def check_square(self) -> Optional[int]:
        if self.board.is_check():
            return self.board.king(self.board.turn)
        return None


def player_label(game: ChessGame, user_id: int) -> str:
    if user_id == 0 or (game.is_ai and user_id == game.black_id):
        return "Archy AI"
    return f"<@{user_id}>"


class ChessManager:
    def __init__(self, store: Optional[ChessStore] = None) -> None:
        self.store = store
        self.active_games: dict[int, ChessGame] = {}
        self.games_by_id: dict[str, ChessGame] = {}
        self._restored = False

    def get_game(self, user_id: int) -> Optional[ChessGame]:
        return self.active_games.get(user_id)

    def get_game_by_id(self, game_id: str) -> Optional[ChessGame]:
        return self.games_by_id.get(game_id)

    def _persist_game(self, game: ChessGame) -> None:
        if self.store is None:
            return
        self.store.save_game(
            game_id=game.game_id,
            white_id=game.white_id,
            black_id=game.black_id,
            fen=game.board.fen(),
            moves=game.moves,
            guild_channel_id=game.guild_channel_id,
            draw_offer_by=game.draw_offer_by,
            is_ai=game.is_ai,
            ai_difficulty=game.ai_difficulty,
            time_limit_seconds=game.time_limit_seconds,
            started_at=game.started_at,
            ends_at=game.ends_at,
            pending_from=game.pending_from,
            last_dm_messages=game.last_dm_messages,
            finished=game.finished,
        )

    def create_game(
        self,
        player1_id: int,
        player2_id: int,
        guild_channel_id: Optional[int] = None,
        time_limit_seconds: Optional[int] = None,
    ) -> ChessGame:
        players = [player1_id, player2_id]
        random.shuffle(players)
        now = time.time() if time_limit_seconds else None
        ends_at = (now + time_limit_seconds) if (now is not None and time_limit_seconds) else None
        game = ChessGame(
            game_id=uuid.uuid4().hex[:12],
            white_id=players[0],
            black_id=players[1],
            guild_channel_id=guild_channel_id,
            time_limit_seconds=time_limit_seconds,
            started_at=now,
            ends_at=ends_at,
        )
        self.active_games[game.white_id] = game
        self.active_games[game.black_id] = game
        self.games_by_id[game.game_id] = game
        self._persist_game(game)
        return game

    def create_solo_game(
        self,
        player_id: int,
        difficulty: str = "medium",
        guild_channel_id: Optional[int] = None,
        time_limit_seconds: Optional[int] = None,
    ) -> ChessGame:
        now = time.time() if time_limit_seconds else None
        ends_at = (now + time_limit_seconds) if (now is not None and time_limit_seconds) else None
        game = ChessGame(
            game_id=uuid.uuid4().hex[:12],
            white_id=player_id,
            black_id=0,
            guild_channel_id=guild_channel_id,
            is_ai=True,
            ai_difficulty=difficulty.lower(),
            time_limit_seconds=time_limit_seconds,
            started_at=now,
            ends_at=ends_at,
        )
        self.active_games[player_id] = game
        self.games_by_id[game.game_id] = game
        self._persist_game(game)
        return game

    def end_game(self, game: ChessGame) -> None:
        game.finished = True
        if game.timer_task is not None and not game.timer_task.done():
            current = None
            try:
                current = asyncio.current_task()
            except RuntimeError:
                current = None
            if game.timer_task is not current:
                game.timer_task.cancel()
        self.active_games.pop(game.white_id, None)
        if game.black_id != 0:
            self.active_games.pop(game.black_id, None)
        self.games_by_id.pop(game.game_id, None)
        if self.store is not None:
            self.store.mark_finished(game.game_id)


def get_chess_manager(bot: discord.Client) -> ChessManager:
    manager = getattr(bot, "_chess_manager", None)
    if manager is None:
        engine = getattr(bot, "engine", None)
        base_dir = getattr(engine, "base_dir", os.getcwd())
        config = getattr(engine, "config", {})
        rel_db = config.get("chess_db_path", "data/chess.db")
        db_path = os.path.join(base_dir, rel_db)
        manager = ChessManager(store=ChessStore(db_path))
        setattr(bot, "_chess_manager", manager)
    return manager


def parse_move(board, text: str):
    """Parse SAN (e.g. e4, Nf3, O-O), UCI (e2e4), or two-square address (e.g. c3 c4, e2 to e4)."""
    cleaned = text.strip()
    try:
        return board.parse_san(cleaned)
    except Exception:
        pass

    normalized = cleaned.lower().replace("->", " ").replace("-", " ")
    parts = [p for p in normalized.split() if p != "to"]
    if len(parts) == 2 and len(parts[0]) == 2 and len(parts[1]) == 2:
        uci_str = parts[0] + parts[1]
    else:
        uci_str = cleaned.lower().replace(" ", "")

    for candidate in (uci_str, f"{uci_str}q"):
        try:
            move = pychess.Move.from_uci(candidate)
            if move in board.legal_moves:
                return move
        except Exception:
            pass
    return None


def _build_game_embed(
    bot: discord.Client,
    game: ChessGame,
    viewer_id: int,
    status_note: Optional[str] = None,
) -> discord.Embed:
    is_black = viewer_id == game.black_id
    turn_id = game.current_turn_id()
    turn_text = "Your turn!" if turn_id == viewer_id else "Opponent's turn..."
    if game.finished:
        turn_text = "Game Over"

    color_label = "Black" if is_black else "White"
    recent_moves = " ".join(game.moves[-10:]) if game.moves else "No moves yet"

    desc_lines = [
        f"**You are playing:** {color_label}",
        f"**Status:** {turn_text}",
        f"**Recent moves:** `{recent_moves}`",
    ]
    if status_note:
        desc_lines.append(f"\n{status_note}")
    if not game.finished and turn_id == viewer_id:
        desc_lines.append(
            "\nClick a piece button below **or** type your move (e.g. `e2 e4`, `c3` then `c4`, `e4`, `Nf3`)."
        )

    embed = build_embed("Real-Time Chess (DM)", "\n".join(desc_lines))
    embed.set_image(url="attachment://board.png")
    return embed


def _build_dm_payload(
    bot: discord.Client,
    game: ChessGame,
    player_id: int,
    status_note: Optional[str] = None,
    selected_from: Optional[int] = None,
    dest_page: int = 0,
) -> tuple[discord.Embed, discord.File, Optional["DMGameView"]]:
    target_squares = None
    if selected_from is not None and not game.finished and game.current_turn_id() == player_id:
        target_squares = {m.to_square for m in game.board.legal_moves if m.from_square == selected_from}

    buf = render_board_png(
        game.board,
        perspective_black=(player_id == game.black_id),
        last_move_squares=game.last_move_squares(),
        check_square=game.check_square(),
        selected_square=selected_from,
        target_squares=target_squares,
    )
    file = discord.File(buf, filename="board.png")
    embed = _build_game_embed(bot, game, player_id, status_note=status_note)
    view = (
        None
        if game.finished
        else DMGameView(
            bot,
            game,
            viewer_id=player_id,
            selected_from=selected_from,
            dest_page=dest_page,
        )
    )
    return embed, file, view


async def send_board_to_player(
    bot: discord.Client,
    game: ChessGame,
    player_id: int,
    status_note: Optional[str] = None,
    selected_from: Optional[int] = None,
) -> bool:
    if player_id == 0:
        return True
    user = bot.get_user(player_id)
    if user is None:
        try:
            user = await bot.fetch_user(player_id)
        except Exception:
            return False

    embed, file, view = _build_dm_payload(
        bot,
        game,
        player_id,
        status_note=status_note,
        selected_from=selected_from,
    )

    try:
        await user.send(embed=embed, file=file, view=view)
        return True
    except discord.Forbidden:
        return False


async def broadcast_game_state(
    bot: discord.Client,
    game: ChessGame,
    status_note: Optional[str] = None,
) -> None:
    await send_board_to_player(bot, game, game.white_id, status_note=status_note)
    await send_board_to_player(bot, game, game.black_id, status_note=status_note)

    if game.finished and game.guild_channel_id:
        channel = bot.get_channel(game.guild_channel_id)
        if channel is not None:
            try:
                await channel.send(
                    embed=build_embed(
                        "Chess Match Finished",
                        f"{player_label(game, game.white_id)} (White) vs {player_label(game, game.black_id)} (Black)\n{status_note or ''}",
                    )
                )
            except Exception:
                pass


def _outcome_text(game: ChessGame, claim_draw: bool = False) -> str:
    outcome = game.board.outcome(claim_draw=claim_draw)
    if outcome is None:
        return "Game ended."
    if outcome.winner is None:
        return f"Draw by {outcome.termination.name.replace('_', ' ').title()}!"
    winner_id = game.white_id if outcome.winner == pychess.WHITE else game.black_id
    return f"Checkmate! {player_label(game, winner_id)} wins!"


async def _finalize_locked(
    bot: discord.Client,
    game: ChessGame,
    *,
    winner_id: Optional[int] = None,
    is_draw: bool = False,
    status_note: str = "",
) -> bool:
    if game.finished:
        return False
    manager = get_chess_manager(bot)
    manager.end_game(game)
    if not game.is_ai:
        record_chess_result(game.white_id, game.black_id, winner_id=winner_id, is_draw=is_draw)
    await broadcast_game_state(bot, game, status_note=status_note)
    return True


async def resign_game(bot: discord.Client, game: ChessGame, user_id: int) -> bool:
    async with game._lock:
        if game.finished or not game.is_player(user_id):
            return False
        winner_id = game.opponent_id(user_id)
        winner_text = player_label(game, winner_id)
        return await _finalize_locked(
            bot,
            game,
            winner_id=winner_id,
            status_note=f"**<@{user_id}> resigned. {winner_text} wins!**",
        )


async def claim_draw_game(bot: discord.Client, game: ChessGame, user_id: int) -> tuple[bool, str]:
    async with game._lock:
        if game.finished:
            return False, "This game is already finished."
        if not game.is_player(user_id):
            return False, "You are not part of this game."
        if not game.board.can_claim_draw():
            return False, "No draw can be claimed right now (requires threefold repetition or 50-move rule)."
        if game.board.can_claim_threefold_repetition():
            reason = "Threefold Repetition"
        else:
            reason = "Fifty-Move Rule"
        await _finalize_locked(
            bot,
            game,
            is_draw=True,
            status_note=f"**<@{user_id}> claimed a draw ({reason}).**",
        )
        return True, reason


async def process_dm_move(
    bot: discord.Client,
    game: ChessGame,
    player_id: int,
    move_text: str,
) -> tuple[bool, Optional[str]]:
    async with game._lock:
        if game.finished:
            return False, "This game is already finished."
        if game.current_turn_id() != player_id:
            return False, "It is not your turn yet."

        cleaned = move_text.strip().lower()
        if len(cleaned) == 2 and cleaned in pychess.SQUARE_NAMES:
            sq = pychess.SQUARE_NAMES.index(cleaned)
            if player_id in game.pending_from:
                from_sq = game.pending_from[player_id]
                combined = f"{pychess.square_name(from_sq)}{cleaned}"
                combined_move = parse_move(game.board, combined)
                if combined_move is not None:
                    move_text = combined
                elif any(m.from_square == sq for m in game.board.legal_moves):
                    game.pending_from[player_id] = sq
                    get_chess_manager(bot)._persist_game(game)
                    await send_board_to_player(
                        bot,
                        game,
                        player_id,
                        status_note=f"Selected **{cleaned}** — now type destination square (e.g. `c4`) or click a button:",
                        selected_from=sq,
                    )
                    return True, None
            elif any(m.from_square == sq for m in game.board.legal_moves):
                game.pending_from[player_id] = sq
                get_chess_manager(bot)._persist_game(game)
                await send_board_to_player(
                    bot,
                    game,
                    player_id,
                    status_note=f"Selected **{cleaned}** — now type destination square (e.g. `c4`) or click a button:",
                    selected_from=sq,
                )
                return True, None

        move = parse_move(game.board, move_text)
        if move is None:
            return False, (
                f"Invalid or illegal move: `{move_text}`. Try `e2 e4`, `c3` then `c4`, SAN (`e4`, `Nf3`), or UCI (`e2e4`)."
            )

        game.pending_from.pop(player_id, None)
        san = game.board.san(move)
        game.board.push(move)
        game.moves.append(san)
        game.draw_offer_by = None

        manager = get_chess_manager(bot)
        note = f"Last move: `{san}`"
        if game.board.is_game_over():
            outcome = game.board.outcome()
            winner_id = None
            is_draw = outcome is None or outcome.winner is None
            if not is_draw:
                winner_id = game.white_id if outcome.winner == pychess.WHITE else game.black_id
            note = f"Last move: `{san}`\n**{_outcome_text(game)}**"
            await _finalize_locked(bot, game, winner_id=winner_id, is_draw=is_draw, status_note=note)
            return True, None

        if game.is_ai and game.current_turn_id() == 0:
            from chess.ai import choose_best_move

            ai_move = choose_best_move(game.board, game.ai_difficulty)
            if ai_move is not None:
                ai_san = game.board.san(ai_move)
                game.board.push(ai_move)
                game.moves.append(ai_san)
                if game.board.is_game_over():
                    outcome = game.board.outcome()
                    winner_id = None
                    is_draw = outcome is None or outcome.winner is None
                    if not is_draw:
                        winner_id = game.white_id if outcome.winner == pychess.WHITE else game.black_id
                    note = f"You played `{san}` • AI played `{ai_san}`\n**{_outcome_text(game)}**"
                    await _finalize_locked(
                        bot, game, winner_id=winner_id, is_draw=is_draw, status_note=note
                    )
                    return True, None
                if game.board.is_check():
                    note = f"You played `{san}` • AI played `{ai_san}` — **Check!**"
                else:
                    note = f"You played `{san}` • AI played `{ai_san}`"
        elif game.board.is_check():
            note = f"Last move: `{san}` — **Check!**"

        manager._persist_game(game)
        await broadcast_game_state(bot, game, status_note=note)
        return True, None


class DrawOfferView(discord.ui.View):
    def __init__(self, bot: discord.Client, game: ChessGame, offerer_id: int) -> None:
        super().__init__(timeout=120)
        self.bot = bot
        self.game = game
        self.offerer_id = offerer_id

    @discord.ui.button(label="Accept Draw", style=discord.ButtonStyle.success)
    async def accept_draw(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        async with self.game._lock:
            if self.game.finished or self.game.draw_offer_by != self.offerer_id:
                await interaction.response.send_message("This draw offer is no longer active.", ephemeral=True)
                return
            await interaction.response.edit_message(content="Draw accepted!", view=None)
            await _finalize_locked(
                self.bot,
                self.game,
                is_draw=True,
                status_note="**Game drawn by mutual agreement.**",
            )

    @discord.ui.button(label="Decline", style=discord.ButtonStyle.danger)
    async def decline_draw(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.game.draw_offer_by = None
        await interaction.response.edit_message(content="Draw offer declined.", view=None)


class DMGameView(discord.ui.View):
    def __init__(
        self,
        bot: discord.Client,
        game: ChessGame,
        viewer_id: Optional[int] = None,
        selected_from: Optional[int] = None,
        dest_page: int = 0,
    ) -> None:
        super().__init__(timeout=None)
        self.bot = bot
        self.game = game
        self.viewer_id = viewer_id
        self.selected_from = selected_from
        self.dest_page = dest_page

        if not game.finished and viewer_id is not None and game.current_turn_id() == viewer_id:
            if self.selected_from is None:
                self._add_piece_buttons()
            else:
                self._add_destination_buttons()

    def _add_piece_buttons(self) -> None:
        legal_moves = list(self.game.board.legal_moves)
        from_squares = sorted({m.from_square for m in legal_moves})
        piece_symbols = {
            pychess.PAWN: "♙",
            pychess.KNIGHT: "♘",
            pychess.BISHOP: "♗",
            pychess.ROOK: "♖",
            pychess.QUEEN: "♕",
            pychess.KING: "♔",
        }
        piece_names = {
            pychess.PAWN: "Pawn",
            pychess.KNIGHT: "Knight",
            pychess.BISHOP: "Bishop",
            pychess.ROOK: "Rook",
            pychess.QUEEN: "Queen",
            pychess.KING: "King",
        }

        for idx, sq in enumerate(from_squares[:20]):
            piece = self.game.board.piece_at(sq)
            sq_name = pychess.square_name(sq)
            emoji = piece_symbols.get(piece.piece_type, "♟") if piece else "♟"
            p_name = piece_names.get(piece.piece_type, "Piece") if piece else "Piece"
            btn = discord.ui.Button(
                label=f"{emoji} {sq_name}",
                style=discord.ButtonStyle.secondary,
                row=idx // 5,
            )

            async def on_piece_click(
                interaction: discord.Interaction,
                square: int = sq,
                piece_label: str = f"{p_name} on {sq_name}",
            ) -> None:
                if self.game.finished or self.game.current_turn_id() != interaction.user.id:
                    await interaction.response.send_message("It is not your turn.", ephemeral=True)
                    return
                await interaction.response.defer()
                embed, file, new_view = _build_dm_payload(
                    self.bot,
                    self.game,
                    interaction.user.id,
                    status_note=f"Selected **{piece_label}** — choose a destination square:",
                    selected_from=square,
                    dest_page=0,
                )
                await interaction.edit_original_response(embed=embed, attachments=[file], view=new_view)

            btn.callback = on_piece_click
            self.add_item(btn)

    def _add_destination_buttons(self) -> None:
        legal_moves = [m for m in self.game.board.legal_moves if m.from_square == self.selected_from]
        unique_moves = []
        seen_uci = set()
        for m in legal_moves:
            if m.promotion and m.promotion != pychess.QUEEN:
                continue
            uci = m.uci()
            if uci in seen_uci:
                continue
            seen_uci.add(uci)
            unique_moves.append(m)

        per_page = 19 if len(unique_moves) > 20 else 20
        start = self.dest_page * per_page
        page_moves = unique_moves[start : start + per_page]

        for idx, m in enumerate(page_moves):
            to_name = pychess.square_name(m.to_square)
            san = self.game.board.san(m)
            is_capture = self.game.board.is_capture(m)
            label = f"⚔ {to_name} ({san})" if is_capture else f"{to_name} ({san})"
            btn = discord.ui.Button(
                label=label[:80],
                style=discord.ButtonStyle.success if is_capture else discord.ButtonStyle.primary,
                row=idx // 5,
            )

            async def on_dest_click(interaction: discord.Interaction, uci_move: str = m.uci()) -> None:
                if self.game.finished or self.game.current_turn_id() != interaction.user.id:
                    await interaction.response.send_message("It is not your turn.", ephemeral=True)
                    return
                await interaction.response.defer()
                ok, err = await process_dm_move(self.bot, self.game, interaction.user.id, uci_move)
                if not ok and err:
                    await interaction.followup.send(err, ephemeral=True)

            btn.callback = on_dest_click
            self.add_item(btn)

        if len(unique_moves) > 20:
            next_page = 0 if start + per_page >= len(unique_moves) else self.dest_page + 1
            more_btn = discord.ui.Button(
                label="More Moves ▶",
                style=discord.ButtonStyle.secondary,
                row=3,
            )

            async def on_more_click(interaction: discord.Interaction, np: int = next_page) -> None:
                if self.game.finished or self.game.current_turn_id() != interaction.user.id:
                    await interaction.response.send_message("It is not your turn.", ephemeral=True)
                    return
                await interaction.response.defer()
                sq_name = pychess.square_name(self.selected_from)
                embed, file, new_view = _build_dm_payload(
                    self.bot,
                    self.game,
                    interaction.user.id,
                    status_note=f"Selected piece on **{sq_name}** (page {np + 1}) — choose destination:",
                    selected_from=self.selected_from,
                    dest_page=np,
                )
                await interaction.edit_original_response(embed=embed, attachments=[file], view=new_view)

            more_btn.callback = on_more_click
            self.add_item(more_btn)

        back_btn = discord.ui.Button(
            label="⬅ Back",
            style=discord.ButtonStyle.secondary,
            row=4,
        )

        async def on_back_click(interaction: discord.Interaction) -> None:
            if self.game.finished or self.game.current_turn_id() != interaction.user.id:
                await interaction.response.send_message("It is not your turn.", ephemeral=True)
                return
            await interaction.response.defer()
            embed, file, new_view = _build_dm_payload(
                self.bot,
                self.game,
                interaction.user.id,
                status_note="Choose a piece below to move:",
                selected_from=None,
            )
            await interaction.edit_original_response(embed=embed, attachments=[file], view=new_view)

        back_btn.callback = on_back_click
        self.add_item(back_btn)

    @discord.ui.button(label="Show Board", style=discord.ButtonStyle.secondary, row=4)
    async def show_board(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True)
        await send_board_to_player(self.bot, self.game, interaction.user.id)

    @discord.ui.button(label="Offer Draw", style=discord.ButtonStyle.primary, row=4)
    async def offer_draw(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.game.finished:
            await interaction.response.send_message("Game is already over.", ephemeral=True)
            return
        if self.game.is_ai:
            await interaction.response.send_message("You cannot offer a draw to Archy AI.", ephemeral=True)
            return
        if self.game.draw_offer_by == interaction.user.id:
            await interaction.response.send_message("You already offered a draw.", ephemeral=True)
            return
        self.game.draw_offer_by = interaction.user.id
        get_chess_manager(self.bot)._persist_game(self.game)
        opp_id = self.game.opponent_id(interaction.user.id)
        opp = self.bot.get_user(opp_id) or await self.bot.fetch_user(opp_id)
        await opp.send(
            f"<@{interaction.user.id}> offered a draw.",
            view=DrawOfferView(self.bot, self.game, interaction.user.id),
        )
        await interaction.response.send_message("Draw offer sent to your opponent's DM.", ephemeral=True)

    @discord.ui.button(label="Resign", style=discord.ButtonStyle.danger, row=4)
    async def resign(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.game.finished:
            await interaction.response.send_message("Game is already over.", ephemeral=True)
            return
        await interaction.response.send_message("You resigned.", ephemeral=True)
        await resign_game(self.bot, self.game, interaction.user.id)


class ChallengeView(discord.ui.View):
    def __init__(
        self,
        bot: discord.Client,
        challenger_id: int,
        opponent_id: int,
        guild_channel_id: Optional[int] = None,
    ) -> None:
        super().__init__(timeout=120)
        self.bot = bot
        self.challenger_id = challenger_id
        self.opponent_id = opponent_id
        self.guild_channel_id = guild_channel_id

    @discord.ui.button(label="Accept", style=discord.ButtonStyle.success)
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.user.id != self.opponent_id:
            await interaction.response.send_message("Only the challenged player can accept.", ephemeral=True)
            return

        manager = get_chess_manager(self.bot)
        if manager.get_game(self.challenger_id) or manager.get_game(self.opponent_id):
            await interaction.response.edit_message(
                embed=build_embed("Chess Challenge", "One of the players is already in an active game."),
                view=None,
            )
            return

        game = manager.create_game(self.challenger_id, self.opponent_id, self.guild_channel_id)
        await interaction.response.edit_message(
            embed=build_embed(
                "Chess Match Started!",
                f"<@{game.white_id}> (White) vs <@{game.black_id}> (Black)\nCheck your DMs to play in real time!",
            ),
            view=None,
        )
        await broadcast_game_state(self.bot, game, status_note="Match started! White moves first.")

    @discord.ui.button(label="Decline", style=discord.ButtonStyle.danger)
    async def decline(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.user.id not in (self.opponent_id, self.challenger_id):
            await interaction.response.send_message("You are not part of this challenge.", ephemeral=True)
            return
        await interaction.response.edit_message(
            embed=build_embed("Chess Challenge Declined", f"<@{interaction.user.id}> declined the challenge."),
            view=None,
        )
