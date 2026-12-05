"""Measure a bot against today's Catanatron.

    python -m catanatron.bench CANDIDATE [--games 600] [--opponent CATANATRON]

Each game seats one CANDIDATE against three opponents (seating is shuffled
by the game). A bot exactly as strong as its opponents wins 25% of the
time; the report gives the win rate with a 95% confidence interval, so a
change only counts as better when the interval clears 25%.
"""

import argparse
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor

from catanatron.game import Game
from catanatron.models.player import Color

COLORS = (Color.RED, Color.BLUE, Color.ORANGE, Color.WHITE)


def _builders():
    # Imported lazily so worker processes only pay for what they use.
    from catanatron.players.minimax import AlphaBetaPlayer
    from catanatron.players.value import ValueFunctionPlayer
    from catanatron.web.players import Catanatron

    builders = {
        "CATANATRON": Catanatron,
        "AB": AlphaBetaPlayer,
        "F": ValueFunctionPlayer,
    }
    try:
        from catanatron.players.strong import StrongCatanatron, variants

        builders["STRONG"] = StrongCatanatron
        builders.update(variants())
    except ImportError:
        pass
    try:
        from catanatron.learn.player import variants as learned_variants

        builders.update(learned_variants())
    except ImportError:
        pass
    return builders


def play_one(args):
    candidate, opponent, seed = args
    builders = _builders()
    players = [builders[candidate](COLORS[0])] + [
        builders[opponent](c) for c in COLORS[1:]
    ]
    game = Game(players, seed=seed)
    game.play()
    winner = game.winning_color()
    state = game.state
    vps = state.player_state[f"P{state.colors.index(COLORS[0])}_ACTUAL_VICTORY_POINTS"]
    return winner == COLORS[0], winner is None, vps, state.num_turns


def wilson(wins, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = wins / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return centre - half, centre + half


def run(candidate, opponent="CATANATRON", games=600, seed=0, workers=None):
    jobs = [(candidate, opponent, seed + i) for i in range(games)]
    started = time.time()
    with ProcessPoolExecutor(max_workers=workers or os.cpu_count()) as pool:
        results = list(pool.map(play_one, jobs, chunksize=4))
    wins = sum(r[0] for r in results)
    unfinished = sum(r[1] for r in results)
    low, high = wilson(wins, games)
    return {
        "candidate": candidate,
        "opponent": opponent,
        "games": games,
        "wins": wins,
        "win_rate": wins / games,
        "ci95": (low, high),
        "unfinished": unfinished,
        "avg_vps": sum(r[2] for r in results) / games,
        "avg_turns": sum(r[3] for r in results) / games,
        "seconds": time.time() - started,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("candidates", nargs="+")
    parser.add_argument("--opponent", default="CATANATRON")
    parser.add_argument("--games", type=int, default=600)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--workers", type=int, default=None)
    args = parser.parse_args()
    for candidate in args.candidates:
        r = run(candidate, args.opponent, args.games, args.seed, args.workers)
        low, high = r["ci95"]
        print(
            f"{candidate:>24} vs 3x {r['opponent']}: "
            f"{r['win_rate']:6.1%} [{low:.1%}, {high:.1%}]  "
            f"({r['wins']}/{r['games']}, avg {r['avg_vps']:.1f} VP, "
            f"{r['avg_turns']:.0f} turns, {r['unfinished']} unfinished, "
            f"{r['seconds']:.0f}s)",
            flush=True,
        )


if __name__ == "__main__":
    main()
