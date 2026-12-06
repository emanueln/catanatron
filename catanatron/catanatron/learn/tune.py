"""Tune Catanatron+'s hand-set weights by win rate.

Instead of predicting winners (catanatron.learn.model), measure playing
strength directly: every candidate is the depth-2 Catanatron+ (D_BASE) with
one or more weights changed, playing against three unchanged D_BASE bots on
the same seeds. 25% means no better.

    python -m catanatron.learn.tune screen OUT.jsonl [--games 800 --seed S]
    python -m catanatron.learn.tune try OUT.jsonl '{"weights": {...}, "strong": {...}}'

`screen` moves one weight at a time, down and up by a factor (or to a few
values for switches), and appends one JSON line per result; `try` measures
any combination.
"""

import argparse
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor

from catanatron.bench import COLORS, wilson

OPPONENT = "D_BASE"

VP = 3e14  # DEFAULT_WEIGHTS["public_vps"]: one public point

#: weights (players/value.py) are multiplied ("weights") or set
#: ("weights_set"); StrongParams are set ("strong"). The stock weights are
#: tiers orders of magnitude apart (a point 3e14, production 1e8, reach 1e4),
#: so production only ever breaks ties; the screen moves terms between tiers
#: as well as within them.
SCREEN = [
    {},  # control: D_BASE itself, same seeds
    *(
        {"weights_set": {"production": k * VP, "enemy_production": -k * VP}}
        for k in (0.01, 0.03, 0.1, 0.3, 1.0)
    ),
    *({"weights_set": {"production": k * VP}} for k in (0.1, 0.3)),
    *(
        {"weights": {name: factor}}
        for name in (
            "enemy_production",
            "reachable_production_1",
            "buildable_nodes",
            "hand_synergy",
            "hand_resources",
            "hand_devs",
            "army_size",
            "longest_road",
        )
        for factor in (0.1, 10.0)
    ),
    {"strong": {"tempo": 0.1}},
    {"strong": {"tempo": 0.4}},
    {"strong": {"hidden_vps": 1.0}},
    {"strong": {"variety": 1.0}},
    {"strong": {"variety": 12.0}},
    {"strong": {"discard_per_card": -0.03 * VP, "discard_scaled": True}},
    {"strong": {"discard_per_card": -0.1 * VP, "discard_scaled": True}},
]


def build(spec, color):
    from catanatron.players.strong import _variant
    from catanatron.players.value import DEFAULT_WEIGHTS

    weights = dict(DEFAULT_WEIGHTS)
    for name, factor in spec.get("weights", {}).items():
        weights[name] *= factor
    weights.update(spec.get("weights_set", {}))
    cls = _variant("TUNED", depth=2, wary=True, weights=weights, **spec.get("strong", {}))
    return cls(color)


def play_one(args):
    from catanatron.bench import _builders
    from catanatron.game import Game

    spec, seed = args
    opponent = _builders()[OPPONENT]
    players = [build(spec, COLORS[0])] + [opponent(c) for c in COLORS[1:]]
    game = Game(players, seed=seed)
    game.play()
    return game.winning_color() == COLORS[0]


def measure(pool, spec, games, seed):
    started = time.time()
    wins = sum(pool.map(play_one, [(spec, seed + i) for i in range(games)], chunksize=4))
    low, high = wilson(wins, games)
    return {
        "spec": spec,
        "games": games,
        "seed": seed,
        "win_rate": wins / games,
        "ci95": [low, high],
        "seconds": round(time.time() - started),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cmd", choices=("screen", "try"))
    parser.add_argument("out")
    parser.add_argument("spec", nargs="?")
    parser.add_argument("--games", type=int, default=800)
    parser.add_argument("--seed", type=int, default=90000)
    args = parser.parse_args()
    specs = SCREEN if args.cmd == "screen" else [json.loads(args.spec)]
    done = set()
    if os.path.exists(args.out):
        with open(args.out) as f:
            done = {json.dumps(json.loads(l)["spec"], sort_keys=True) for l in f}
    with ProcessPoolExecutor() as pool:
        for spec in specs:
            if json.dumps(spec, sort_keys=True) in done:
                continue  # resumable
            result = measure(pool, spec, args.games, args.seed)
            print(
                f"{result['win_rate']:6.1%} [{result['ci95'][0]:.1%}, "
                f"{result['ci95'][1]:.1%}]  {json.dumps(spec)}",
                flush=True,
            )
            with open(args.out, "a") as f:
                f.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()
