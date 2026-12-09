"""Play many seeded games and check the rules after every move.

    python -m catanatron.fuzz [--games 500] [--start 0] [--workers N] [--slow]

Each seed picks its own table (2-4 seats drawn from a pool of bots that
play very differently, including ones that trade with each other) and its
own options (map, number placement, discard limit, house rules, points to
win). After every action, catanatron.invariants checks the state; the first
violation or crash ends that game and is reported with the seed and the
move, so it can be replayed:

    python -m catanatron.fuzz --start SEED --games 1 --verbose

``--slow`` adds the search bots (AlphaBeta, Catanatron+), which find
different positions but are ~50x slower. Failures are also written as JSON
lines to logs/fuzz-failures.jsonl.
"""

import argparse
import json
import os
import random
import time
import traceback
from concurrent.futures import ProcessPoolExecutor

from catanatron.game import TURNS_LIMIT, Game
from catanatron.invariants import check_action, check_invariants
from catanatron.models.map import BASE_MAP_TEMPLATE, MINI_MAP_TEMPLATE, CatanMap
from catanatron.models.player import Color, RandomPlayer

COLORS = (Color.RED, Color.BLUE, Color.ORANGE, Color.WHITE)
FAST = ("R", "W", "VP", "F")
SLOW = ("AB", "STRONG")


def _make(code, color):
    if code == "R":
        return RandomPlayer(color)
    if code == "W":
        from catanatron.players.weighted_random import WeightedRandomPlayer

        return WeightedRandomPlayer(color)
    if code == "VP":
        from catanatron.players.search import VictoryPointPlayer

        return VictoryPointPlayer(color)
    if code == "F":
        from catanatron.players.value import ValueFunctionPlayer

        return ValueFunctionPlayer(color)
    if code == "AB":
        from catanatron.players.minimax import AlphaBetaPlayer

        return AlphaBetaPlayer(color, AlphaBetaPlayer.Params(depth=1, prunning=True))
    if code == "STRONG":
        from catanatron.web.players import Catanatron

        return Catanatron(color)
    raise ValueError(code)


def table_for(seed, slow=False):
    """The seats and options a seed stands for (deterministic)."""
    rng = random.Random(f"fuzz-{seed}")
    pool = FAST + (SLOW if slow else ())
    seats = rng.choice((2, 3, 4, 4, 4))
    codes = [rng.choice(pool) for _ in range(seats)]
    options = {
        "map": rng.choice(("BASE", "BASE", "BASE", "MINI")),
        "number_placement": rng.choice(("official_spiral", "random")),
        "discard_limit": rng.choice((7, 7, 7, 5, 9)),
        "friendly_robber": rng.random() < 0.3,
        "starting_cards_from_both": rng.random() < 0.3,
        "vps_to_win": rng.choice((10, 10, 10, 6, 15)),
    }
    return codes, options


def run_seed(seed, slow=False, verbose=False):
    """Plays one game; returns None if every state was sound, else a report."""
    codes, options = table_for(seed, slow)
    players = [_make(code, color) for code, color in zip(codes, COLORS)]
    template = MINI_MAP_TEMPLATE if options["map"] == "MINI" else BASE_MAP_TEMPLATE
    catan_map = CatanMap.from_template(
        template, options["number_placement"], rng=random.Random(seed)
    )
    game = Game(
        players,
        seed=seed,
        catan_map=catan_map,
        discard_limit=options["discard_limit"],
        friendly_robber=options["friendly_robber"],
        starting_cards_from_both=options["starting_cards_from_both"],
        vps_to_win=options["vps_to_win"],
    )
    report = {"seed": seed, "players": codes, "options": options}

    problems = check_invariants(game)
    tick = 0
    last_action = None
    while not problems and game.winning_color() is None:
        if game.state.num_turns >= TURNS_LIMIT:
            break
        try:
            before = game.copy()
            record = game.play_tick()
        except Exception:
            return {
                **report,
                "tick": tick,
                "after": str(last_action),
                "prompt": str(game.state.current_prompt),
                "crash": traceback.format_exc(limit=8),
            }
        last_action = record.action if record is not None else None
        tick += 1
        if verbose:
            print(tick, last_action)
        problems = check_action(before, last_action) + check_invariants(game)

    if problems:
        return {**report, "tick": tick, "after": str(last_action), "problems": problems}
    return None


def _run(args):
    seed, slow = args
    return seed, run_seed(seed, slow)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--games", type=int, default=500)
    parser.add_argument("--start", type=int, default=0, help="first seed")
    parser.add_argument("--workers", type=int, default=os.cpu_count())
    parser.add_argument("--slow", action="store_true", help="add search bots")
    parser.add_argument("--verbose", action="store_true", help="print each move")
    parser.add_argument("--log", default="logs/fuzz-failures.jsonl")
    args = parser.parse_args()

    seeds = range(args.start, args.start + args.games)
    started = time.time()
    failures = []
    if args.verbose or args.workers == 1:
        results = ((s, run_seed(s, args.slow, args.verbose)) for s in seeds)
    else:
        pool = ProcessPoolExecutor(args.workers)
        results = pool.map(_run, [(s, args.slow) for s in seeds], chunksize=4)
    for seed, failure in results:
        if failure is None:
            continue
        failures.append(failure)
        detail = failure.get("problems") or [failure["crash"].strip().splitlines()[-1]]
        print(
            f"seed {seed} {'+'.join(failure['players'])} tick {failure['tick']}"
            f" after {failure['after']}:"
        )
        for line in detail[:5]:
            print(f"    {line}")

    elapsed = time.time() - started
    print(f"{args.games} games, {len(failures)} failing, {elapsed:.0f}s")
    if failures:
        os.makedirs(os.path.dirname(args.log) or ".", exist_ok=True)
        with open(args.log, "a") as log:
            for failure in failures:
                log.write(json.dumps(failure) + "\n")
        print(f"details: {args.log}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
