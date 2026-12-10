import random
from chess.service import pychess

PIECE_VALUES = {
    pychess.PAWN: 100,
    pychess.KNIGHT: 320,
    pychess.BISHOP: 330,
    pychess.ROOK: 500,
    pychess.QUEEN: 900,
    pychess.KING: 20000,
}

PAWN_TABLE = [
    0, 0, 0, 0, 0, 0, 0, 0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
    5, 5, 10, 25, 25, 10, 5, 5,
    0, 0, 0, 20, 20, 0, 0, 0,
    5, -5, -10, 0, 0, -10, -5, 5,
    5, 10, 10, -20, -20, 10, 10, 5,
    0, 0, 0, 0, 0, 0, 0, 0,
]

KNIGHT_TABLE = [
    -50, -40, -30, -30, -30, -30, -40, -50,
    -40, -20, 0, 0, 0, 0, -20, -40,
    -30, 0, 10, 15, 15, 10, 0, -30,
    -30, 5, 15, 20, 20, 15, 5, -30,
    -30, 0, 15, 20, 20, 15, 0, -30,
    -30, 5, 10, 15, 15, 10, 5, -30,
    -40, -20, 0, 5, 5, 0, -20, -40,
    -50, -40, -30, -30, -30, -30, -40, -50,
]


def evaluate_board(board) -> int:
    if board.is_checkmate():
        return -99999 if board.turn == pychess.WHITE else 99999
    if board.is_stalemate() or board.is_insufficient_material():
        return 0

    score = 0
    for sq, piece in board.piece_map().items():
        val = PIECE_VALUES.get(piece.piece_type, 0)
        rank = pychess.square_rank(sq)
        file = pychess.square_file(sq)
        idx = (7 - rank) * 8 + file if piece.color == pychess.WHITE else rank * 8 + file

        if piece.piece_type == pychess.PAWN:
            val += PAWN_TABLE[idx]
        elif piece.piece_type == pychess.KNIGHT:
            val += KNIGHT_TABLE[idx]

        score += val if piece.color == pychess.WHITE else -val
    return score


def _minimax(board, depth: int, alpha: int, beta: int, maximizing: bool) -> int:
    if depth == 0 or board.is_game_over():
        return evaluate_board(board)

    moves = list(board.legal_moves)
    moves.sort(key=lambda m: board.is_capture(m), reverse=True)

    if maximizing:
        max_eval = -100000
        for move in moves:
            board.push(move)
            ev = _minimax(board, depth - 1, alpha, beta, False)
            board.pop()
            if ev > max_eval:
                max_eval = ev
            if ev > alpha:
                alpha = ev
            if beta <= alpha:
                break
        return max_eval
    else:
        min_eval = 100000
        for move in moves:
            board.push(move)
            ev = _minimax(board, depth - 1, alpha, beta, True)
            board.pop()
            if ev < min_eval:
                min_eval = ev
            if ev < beta:
                beta = ev
            if beta <= alpha:
                break
        return min_eval


def choose_best_move(board, difficulty: str = "medium"):
    depth_map = {"easy": 1, "medium": 2, "hard": 3}
    depth = depth_map.get(difficulty.lower(), 2)
    legal = list(board.legal_moves)
    if not legal:
        return None

    random.shuffle(legal)
    maximizing = board.turn == pychess.WHITE
    best_move = legal[0]
    best_val = -100000 if maximizing else 100000

    for move in legal:
        board.push(move)
        val = _minimax(board, depth - 1, -100000, 100000, not maximizing)
        board.pop()
        if maximizing and val > best_val:
            best_val = val
            best_move = move
        elif not maximizing and val < best_val:
            best_val = val
            best_move = move

    return best_move
