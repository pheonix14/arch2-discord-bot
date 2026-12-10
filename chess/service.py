import os
import random
import sys
from dataclasses import dataclass, field
from typing import Optional

import discord

from chess.board_render import render_board_png
from chess.ranks import record_chess_result
from helper import build_embed


def _import_python_chess():
    """Import site-packages python-chess without being shadowed by local chess/."""
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    orig_path = list(sys.path)
    orig_mod = sys.modules.pop("chess", None)
    try:
        sys.path = [p for p in orig_path if os.path.abspath(p or ".") != repo_root]
        import importlib

        return importlib.import_module("chess")
    finally:
        sys.path = orig_path
        if orig_mod is not None:
            sys.modules["chess"] = orig_mod


pychess = _import_python_chess()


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


class ChessManager:
    def __init__(self) -> None:
        self.active_games: dict[int, ChessGame] = {}

    def get_game(self, user_id: int) -> Optional[ChessGame]:
        return self.active_games.get(user_id)

    def create_game(
        self,
        player1_id: int,
        player2_id: int,
        guild_channel_id: Optional[int] = None,
    ) -> ChessGame:
        players = [player1_id, player2_id]
        random.shuffle(players)
        game = ChessGame(
            game_id=f"{players[0]}-{players[1]}",
            white_id=players[0],
            black_id=players[1],
            guild_channel_id=guild_channel_id,
        )
        self.active_games[game.white_id] = game
        self.active_games[game.black_id] = game
        return game

    def create_solo_game(
        self,
        player_id: int,
        difficulty: str = "medium",
        guild_channel_id: Optional[int] = None,
    ) -> ChessGame:
        game = ChessGame(
            game_id=f"{player_id}-AI",
            white_id=player_id,
            black_id=0,
            guild_channel_id=guild_channel_id,
            is_ai=True,
            ai_difficulty=difficulty.lower(),
        )
        self.active_games[player_id] = game
        return game

    def end_game(self, game: ChessGame) -> None:
        game.finished = True
        self.active_games.pop(game.white_id, None)
        self.active_games.pop(game.black_id, None)


def get_chess_manager(bot: discord.Client) -> ChessManager:
    manager = getattr(bot, "_chess_manager", None)
    if manager is None:
        manager = ChessManager()
        setattr(bot, "_chess_manager", manager)
    return manager


def parse_move(board, text: str):
    """Parse SAN (e.g. e4, Nf3, O-O) or UCI (e.g. e2e4, e7e8q) move."""
    cleaned = text.strip()
    try:
        return board.parse_san(cleaned)
    except Exception:
        pass
    try:
        move = pychess.Move.from_uci(cleaned.lower())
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
        desc_lines.append("\nType your move directly here (e.g. `e4`, `Nf3`, `O-O`, `e2e4`).")

    embed = build_embed("Real-Time Chess (DM)", "\n".join(desc_lines))
    embed.set_image(url="attachment://board.png")
    return embed


async def send_board_to_player(
    bot: discord.Client,
    game: ChessGame,
    player_id: int,
    status_note: Optional[str] = None,
) -> bool:
    if player_id == 0:
        return True
    user = bot.get_user(player_id)
    if user is None:
        try:
            user = await bot.fetch_user(player_id)
        except Exception:
            return False

    buf = render_board_png(
        game.board,
        perspective_black=(player_id == game.black_id),
        last_move_squares=game.last_move_squares(),
        check_square=game.check_square(),
    )
    file = discord.File(buf, filename="board.png")
    embed = _build_game_embed(bot, game, player_id, status_note=status_note)
    view = None if game.finished else DMGameView(bot, game, viewer_id=player_id)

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
                        f"<@{game.white_id}> (White) vs <@{game.black_id}> (Black)\n{status_note or ''}",
                    )
                )
            except Exception:
                pass


def _outcome_text(game: ChessGame) -> str:
    outcome = game.board.outcome()
    if outcome is None:
        return "Game ended."
    if outcome.winner is None:
        return f"Draw by {outcome.termination.name.replace('_', ' ').title()}!"
    winner_id = game.white_id if outcome.winner == pychess.WHITE else game.black_id
    return f"Checkmate! <@{winner_id}> wins!"


async def process_dm_move(
    bot: discord.Client,
    game: ChessGame,
    player_id: int,
    move_text: str,
) -> tuple[bool, Optional[str]]:
    if game.finished:
        return False, "This game is already finished."
    if game.current_turn_id() != player_id:
        return False, "It is not your turn yet."

    move = parse_move(game.board, move_text)
    if move is None:
        return False, f"Invalid or illegal move: `{move_text}`. Try SAN (e.g. `e4`, `Nf3`) or UCI (e.g. `e2e4`)."

    san = game.board.san(move)
    game.board.push(move)
    game.moves.append(san)
    game.draw_offer_by = None

    note = f"Last move: `{san}`"
    if game.board.is_game_over():
        manager = get_chess_manager(bot)
        manager.end_game(game)
        outcome = game.board.outcome()
        if outcome is None or outcome.winner is None:
            record_chess_result(game.white_id, game.black_id, is_draw=True)
        else:
            winner_id = game.white_id if outcome.winner == pychess.WHITE else game.black_id
            record_chess_result(game.white_id, game.black_id, winner_id=winner_id)
        note = f"Last move: `{san}`\n**{_outcome_text(game)}**"
    elif game.is_ai and game.current_turn_id() == 0:
        from chess.ai import choose_best_move

        ai_move = choose_best_move(game.board, game.ai_difficulty)
        if ai_move is not None:
            ai_san = game.board.san(ai_move)
            game.board.push(ai_move)
            game.moves.append(ai_san)
            if game.board.is_game_over():
                manager = get_chess_manager(bot)
                manager.end_game(game)
                outcome = game.board.outcome()
                if outcome is None or outcome.winner is None:
                    record_chess_result(game.white_id, game.black_id, is_draw=True)
                else:
                    winner_id = game.white_id if outcome.winner == pychess.WHITE else game.black_id
                    record_chess_result(game.white_id, game.black_id, winner_id=winner_id)
                note = f"You played `{san}` • AI played `{ai_san}`\n**{_outcome_text(game)}**"
            elif game.board.is_check():
                note = f"You played `{san}` • AI played `{ai_san}` — **Check!**"
            else:
                note = f"You played `{san}` • AI played `{ai_san}`"
    elif game.board.is_check():
        note = f"Last move: `{san}` — **Check!**"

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
        if self.game.finished or self.game.draw_offer_by != self.offerer_id:
            await interaction.response.send_message("This draw offer is no longer active.", ephemeral=True)
            return
        get_chess_manager(self.bot).end_game(self.game)
        record_chess_result(self.game.white_id, self.game.black_id, is_draw=True)
        await interaction.response.edit_message(content="Draw accepted!", view=None)
        await broadcast_game_state(self.bot, self.game, status_note="**Game drawn by mutual agreement.**")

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
    ) -> None:
        super().__init__(timeout=None)
        self.bot = bot
        self.game = game
        self.viewer_id = viewer_id
        self.selected_from = selected_from

        if not game.finished and viewer_id is not None and game.current_turn_id() == viewer_id:
            self._add_piece_and_square_selects()

    def _add_piece_and_square_selects(self) -> None:
        legal_moves = list(self.game.board.legal_moves)
        from_squares = sorted({m.from_square for m in legal_moves})
        piece_names = {
            pychess.PAWN: "Pawn",
            pychess.KNIGHT: "Knight",
            pychess.BISHOP: "Bishop",
            pychess.ROOK: "Rook",
            pychess.QUEEN: "Queen",
            pychess.KING: "King",
        }

        piece_options = []
        for sq in from_squares[:25]:
            piece = self.game.board.piece_at(sq)
            sq_name = pychess.square_name(sq)
            p_label = piece_names.get(piece.piece_type, "Piece") if piece else "Piece"
            piece_options.append(
                discord.SelectOption(
                    label=f"{p_label} on {sq_name}",
                    value=str(sq),
                    default=(self.selected_from == sq),
                )
            )

        if piece_options:
            piece_select = discord.ui.Select(
                placeholder="1. Select a piece to move...",
                options=piece_options,
                row=0,
            )

            async def on_piece_select(interaction: discord.Interaction) -> None:
                self.selected_from = int(piece_select.values[0])
                new_view = DMGameView(
                    self.bot,
                    self.game,
                    viewer_id=interaction.user.id,
                    selected_from=self.selected_from,
                )
                await interaction.response.edit_message(view=new_view)

            piece_select.callback = on_piece_select
            self.add_item(piece_select)

        if self.selected_from is not None:
            dest_moves = [m for m in legal_moves if m.from_square == self.selected_from]
            dest_options = []
            seen_uci = set()
            for m in dest_moves:
                if m.promotion and m.promotion != pychess.QUEEN:
                    continue
                uci = m.uci()
                if uci in seen_uci:
                    continue
                seen_uci.add(uci)
                to_name = pychess.square_name(m.to_square)
                san = self.game.board.san(m)
                dest_options.append(discord.SelectOption(label=f"Move to {to_name} ({san})", value=uci))
                if len(dest_options) >= 25:
                    break

            if dest_options:
                dest_select = discord.ui.Select(
                    placeholder="2. Select destination block...",
                    options=dest_options,
                    row=1,
                )

                async def on_dest_select(interaction: discord.Interaction) -> None:
                    await interaction.response.defer()
                    uci = dest_select.values[0]
                    ok, err = await process_dm_move(self.bot, self.game, interaction.user.id, uci)
                    if not ok and err:
                        await interaction.followup.send(err, ephemeral=True)

                dest_select.callback = on_dest_select
                self.add_item(dest_select)
        else:
            placeholder_select = discord.ui.Select(
                placeholder="2. Select destination block (pick a piece first)...",
                options=[discord.SelectOption(label="Select a piece above first", value="none")],
                disabled=True,
                row=1,
            )
            self.add_item(placeholder_select)

    @discord.ui.button(label="Show Board", style=discord.ButtonStyle.secondary, row=2)
    async def show_board(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True)
        await send_board_to_player(self.bot, self.game, interaction.user.id)

    @discord.ui.button(label="Offer Draw", style=discord.ButtonStyle.primary, row=2)
    async def offer_draw(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.game.finished:
            await interaction.response.send_message("Game is already over.", ephemeral=True)
            return
        if self.game.draw_offer_by == interaction.user.id:
            await interaction.response.send_message("You already offered a draw.", ephemeral=True)
            return
        self.game.draw_offer_by = interaction.user.id
        opp_id = self.game.opponent_id(interaction.user.id)
        opp = self.bot.get_user(opp_id) or await self.bot.fetch_user(opp_id)
        await opp.send(
            f"<@{interaction.user.id}> offered a draw.",
            view=DrawOfferView(self.bot, self.game, interaction.user.id),
        )
        await interaction.response.send_message("Draw offer sent to your opponent's DM.", ephemeral=True)

    @discord.ui.button(label="Resign", style=discord.ButtonStyle.danger, row=2)
    async def resign(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.game.finished:
            await interaction.response.send_message("Game is already over.", ephemeral=True)
            return
        winner_id = self.game.opponent_id(interaction.user.id)
        get_chess_manager(self.bot).end_game(self.game)
        record_chess_result(self.game.white_id, self.game.black_id, winner_id=winner_id)
        await interaction.response.send_message("You resigned.", ephemeral=True)
        await broadcast_game_state(
            self.bot,
            self.game,
            status_note=f"**<@{interaction.user.id}> resigned. <@{winner_id}> wins!**",
        )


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
