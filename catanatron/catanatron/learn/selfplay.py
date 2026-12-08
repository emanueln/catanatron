"""Play bot games and save them for learning a value function.

    python -m catanatron.learn.selfplay OUT_DIR --games 20000 [--seed 0]

Each game is saved as one JSON line (gzip, one file per 500 games): the seed,
which bot sat in each seat, the winner, and every action with its result
(dice, cards drawn), so `replay` rebuilds every position exactly. Seats are
drawn from a mix of bots so the positions cover more than one style.
"""

import argparse
import gzip
import json
import os
import random
import time
from concurrent.futures import ProcessPoolExecutor

from catanatron.models.player import Color

COLORS = (Color.RED, Color.BLUE, Color.ORANGE, Color.WHITE)
#: Bot key -> share of seats.
MIX = {"D_BASE": 0.4, "CATANATRON": 0.3, "PORT_RUNNER": 0.2, "F": 0.1}
CHUNK = 500


def _builders():
    from catanatron.bench import _builders as bench_builders

    return bench_builders()


def _seats(seed):
    rng = random.Random(seed * 7919 + 17)
    keys, weights = zip(*MIX.items())
    return [rng.choices(keys, weights)[0] for _ in COLORS]


def build_game(seed, seats, builders=None):
    from catanatron.game import Game

    builders = builders or _builders()
    players = [builders[key](color) for key, color in zip(seats, COLORS)]
    return Game(players, seed=seed)


def play_one(seed):
    from catanatron.serialization import action_record_to_json

    seats = _seats(seed)
    game = build_game(seed, seats)
    game.play()
    winner = game.winning_color()
    return json.dumps(
        {
            "seed": seed,
            "seats": seats,
            "colors": [c.value for c in game.state.colors],
            "winner": winner.value if winner else None,
            "records": [action_record_to_json(r) for r in game.state.action_records],
        }
    )


def replay(doc, builders=None):
    """Yield the game after each action of a saved game (the same object,
    mutated), starting from the empty board."""
    from catanatron.serialization import action_record_from_json

    game = build_game(doc["seed"], doc["seats"], builders)
    assert [c.value for c in game.state.colors] == doc["colors"], "seating differs"
    yield game
    for payload in doc["records"]:
        record = action_record_from_json(payload)
        game.execute(record.action, validate_action=False, action_record=record)
        yield game


def iter_games(out_dir):
    for name in sorted(os.listdir(out_dir)):
        if name.endswith(".jsonl.gz"):
            with gzip.open(os.path.join(out_dir, name), "rt") as f:
                for line in f:
                    yield json.loads(line)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out_dir")
    parser.add_argument("--games", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--workers", type=int, default=None)
    args = parser.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    start = time.time()
    with ProcessPoolExecutor(args.workers) as pool:
        for chunk_start in range(0, args.games, CHUNK):
            path = os.path.join(
                args.out_dir, f"games_{args.seed + chunk_start:07d}.jsonl.gz"
            )
            if os.path.exists(path):
                continue  # resumable
            seeds = range(
                args.seed + chunk_start,
                args.seed + min(chunk_start + CHUNK, args.games),
            )
            lines = list(pool.map(play_one, seeds, chunksize=4))
            with gzip.open(path + ".tmp", "wt") as f:
                f.write("\n".join(lines) + "\n")
            os.replace(path + ".tmp", path)
            done = chunk_start + len(lines)
            rate = done / (time.time() - start)
            print(
                f"{done}/{args.games} games, {rate:.1f}/s, "
                f"eta {(args.games - done) / rate / 60:.0f} min",
                flush=True,
            )


if __name__ == "__main__":
    main()
