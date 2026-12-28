"""
Annotate chess.com PGN games with Stockfish evals, in lichess style:
    1. e4 { [%eval 0.18] [%clk 0:10:00] } 1... e5 { [%eval 0.21] [%clk 0:10:00] } ...

Setup:
    pip install chess
    Set STOCKFISH_PATH below to your stockfish executable.

Run:
    python analyzedgames.py
"""

import os
import chess
import chess.engine
import chess.pgn

# ----------------------------- SETTINGS -----------------------------
# Path to the stockfish executable (find the .exe inside your stockfish folder)
STOCKFISH_PATH = r"stockfish/stockfish-windows-x86-64-universal.exe"

INPUT_PGN = "chesscom_games.pgn"
OUTPUT_PGN = "annotated_games.pgn"

# Analysis strength. Use ONE of these (the other should be None).
DEPTH = 16          # e.g. 16; higher = stronger but slower
TIME_PER_MOVE = None  # e.g. 0.1 (seconds per position) instead of depth

THREADS = 4         # CPU threads for stockfish
HASH_MB = 512       # hash table size in MB
# --------------------------------------------------------------------


def make_limit():
    if TIME_PER_MOVE is not None:
        return chess.engine.Limit(time=TIME_PER_MOVE)
    return chess.engine.Limit(depth=DEPTH)


def game_key(game):
    h = game.headers
    return "|".join(
        h.get(k, "") for k in ("Date", "White", "Black", "EndTime", "Result")
    )


def load_done_keys(path):
    """Keys of games already written to the output, so the script can resume."""
    done = set()
    if not os.path.exists(path):
        return done
    with open(path, encoding="utf-8") as f:
        while True:
            headers = chess.pgn.read_headers(f)
            if headers is None:
                break
            done.add(
                "|".join(
                    headers.get(k, "")
                    for k in ("Date", "White", "Black", "EndTime", "Result")
                )
            )
    return done


def annotate_game(game, engine, limit):
    """Add [%eval] to every move's comment (keeps the existing [%clk])."""
    board = game.board()
    node = game
    while node.variations:
        node = node.variation(0)
        board.push(node.move)

        if board.is_game_over():
            # Checkmate / stalemate: nothing to analyse (lichess omits eval here too).
            continue

        info = engine.analyse(board, limit)
        node.set_eval(info["score"])  # stored from White's point of view

    game.headers["Annotator"] = "stockfish"
    return game


def main():
    if not os.path.exists(STOCKFISH_PATH):
        raise SystemExit(f"Stockfish not found at: {STOCKFISH_PATH}\nEdit STOCKFISH_PATH.")

    done = load_done_keys(OUTPUT_PGN)
    if done:
        print(f"Resuming: {len(done)} games already annotated, skipping them.")

    limit = make_limit()
    engine = chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH)
    engine.configure({"Threads": THREADS, "Hash": HASH_MB})

    count = 0
    try:
        with open(INPUT_PGN, encoding="utf-8") as fin, open(
            OUTPUT_PGN, "a", encoding="utf-8"
        ) as fout:
            while True:
                game = chess.pgn.read_game(fin)
                if game is None:
                    break

                if game_key(game) in done:
                    continue

                try:
                    annotate_game(game, engine, limit)
                except Exception as e:  # keep going if one game is broken
                    print(f"Skipping a broken game ({game.headers.get('White')} vs "
                          f"{game.headers.get('Black')}): {e}")
                    continue

                exporter = chess.pgn.FileExporter(fout)
                game.accept(exporter)
                fout.flush()

                count += 1
                print(
                    f"[{count}] {game.headers.get('Date')} "
                    f"{game.headers.get('White')} vs {game.headers.get('Black')} done"
                )
    finally:
        engine.quit()

    print(f"Finished. Annotated {count} new games -> {OUTPUT_PGN}")


if __name__ == "__main__":
    main()