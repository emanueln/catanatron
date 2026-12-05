"""A learned value function: who wins from here?

Every player at the table gets a feature vector describing their position
(points, production, hand, ports, reach...). A single weight vector scores
each one, and a softmax over the table turns scores into win chances:

    P(player j wins) = exp(w . x_j) / sum_k exp(w . x_k)

The weights are fit on self-play games (catanatron.learn.selfplay) by
maximum likelihood. A bot then values a position as log P(it wins), which
also makes it care about the leader: their score shrinks everyone else's
chances.

    python -m catanatron.learn.model extract GAMES_DIR DATA.npz [--rate 0.05]
    python -m catanatron.learn.model fit DATA.npz WEIGHTS.json
"""

import argparse
import json
import math
import os
import random
from concurrent.futures import ProcessPoolExecutor

from catanatron.models.enums import CITY, RESOURCES, SETTLEMENT
from catanatron.players.strong import (
    _best_target,
    _production,
    _scarcity_weights,
)
from catanatron.players.trade_tempo import hand_tempo
from catanatron.state_functions import player_key

PROGRESS_CARDS = ("KNIGHT", "MONOPOLY", "YEAR_OF_PLENTY", "ROAD_BUILDING")


def feature_names(n_players=4):
    names = ["vp_public", "vp_hidden", "vp_at_least_7", "vp_at_least_8", "vp_at_least_9"]
    names += [f"prod_{r.lower()}" for r in RESOURCES]
    names += ["prod_scarce", "prod_kinds", "prod_x_need"]
    names += ["settlements", "cities", "roads", "road_length", "has_road"]
    names += ["has_army", "knights_played"]
    names += [f"hand_{r.lower()}" for r in RESOURCES]
    names += ["hand_total", "over_limit"]
    names += [f"dev_{c.lower()}" for c in PROGRESS_CARDS]
    names += ["port_3to1", "ports_2to1", "port_2to1_production"]
    names += ["best_target", "buildable_now", "tempo"]
    names += [f"to_move_in_{k}" for k in range(n_players)]
    return names


def table_features(game):
    """Rows [n_players][n_features] of floats, in seat order (state.colors).
    Plain Python: the server plays with this and has no numpy."""
    state = game.state
    colors = state.colors
    n = len(colors)
    board = state.board
    sample = _production(game, colors[0])  # P{i} is seat i
    scarce = _scarcity_weights(board.map, 1.0)
    current = state.current_player_index
    rows = []
    for i, color in enumerate(colors):
        key = player_key(state, color)
        ps = state.player_state
        public = ps[f"{key}_VICTORY_POINTS"]
        actual = ps[f"{key}_ACTUAL_VICTORY_POINTS"]
        prod = [sample[f"EFFECTIVE_P{i}_{r}_PRODUCTION"] for r in RESOURCES]
        prod_scarce = sum(p * scarce[r] for p, r in zip(prod, RESOURCES))
        hand = [ps[f"{key}_{r}_IN_HAND"] for r in RESOURCES]
        ports = board.get_player_port_resources(color)
        port_2to1 = [r for r in ports if r is not None]
        settlements = len(state.buildings_by_color[color][SETTLEMENT])
        cities = len(state.buildings_by_color[color][CITY])
        rates = [n * p for p in prod]
        if state.is_initial_build_phase:
            target = buildable = tempo = 0.0
        else:
            target = _best_target(state, color, scarce, 0.6)
            buildable = len(board.buildable_node_ids(color))
            tempo = hand_tempo(game, color, hand, rates)
        row = [
            public,
            actual - public,
            actual >= 7,
            actual >= 8,
            actual >= 9,
            *(36 * p for p in prod),
            36 * prod_scarce,
            sum(p > 0 for p in prod),
            36 * prod_scarce * max(10 - actual, 0) / 10,
            settlements,
            cities,
            15 - ps[f"{key}_ROADS_AVAILABLE"],
            ps[f"{key}_LONGEST_ROAD_LENGTH"],
            ps[f"{key}_HAS_ROAD"],
            ps[f"{key}_HAS_ARMY"],
            ps[f"{key}_PLAYED_KNIGHT"],
            *hand,
            sum(hand),
            sum(hand) > state.discard_limit,
            *(ps[f"{key}_{c}_IN_HAND"] for c in PROGRESS_CARDS),
            None in ports,
            len(port_2to1),
            36 * sum(prod[RESOURCES.index(r)] for r in port_2to1),
            36 * target,
            buildable,
            tempo,
            *((((i - current) % n) == k) for k in range(n)),
        ]
        rows.append([float(v) for v in row])
    return rows


# ===== extraction =====
def _extract_game(args):
    import numpy as np

    from catanatron.learn.selfplay import replay

    doc, rate = args
    if doc["winner"] is None:
        return None
    rng = random.Random(doc["seed"])
    winner = doc["colors"].index(doc["winner"])
    xs = []
    for game in replay(doc):
        if game.winning_color() is not None:
            break
        if rng.random() < rate:
            xs.append(table_features(game))
    if not xs:
        return None
    return np.asarray(xs, dtype=np.float32), winner


def extract(games_dir, out, rate):
    import numpy as np

    from catanatron.learn.selfplay import iter_games

    X, y, gid = [], [], []
    with ProcessPoolExecutor() as pool:
        jobs = ((doc, rate) for doc in iter_games(games_dir))
        for g, result in enumerate(pool.map(_extract_game, jobs, chunksize=8)):
            if result is None:
                continue
            xs, winner = result
            X.append(xs)
            y.append(np.full(len(xs), winner, dtype=np.int64))
            gid.append(np.full(len(xs), g, dtype=np.int64))
            if g % 1000 == 0:
                print(f"{g} games, {sum(len(a) for a in X)} positions", flush=True)
    np.savez_compressed(
        out, X=np.concatenate(X), y=np.concatenate(y), game=np.concatenate(gid)
    )


# ===== fitting =====
def _loss_grad(w, X, y, l2):
    import numpy as np

    logits = X @ w  # [N, players]
    logits -= logits.max(axis=1, keepdims=True)
    p = np.exp(logits)
    p /= p.sum(axis=1, keepdims=True)
    n = len(y)
    loss = -np.log(p[np.arange(n), y] + 1e-12).mean() + l2 * (w @ w)
    onehot = np.zeros_like(p)
    onehot[np.arange(n), y] = 1
    grad = np.einsum("np,npf->f", p - onehot, X) / n + 2 * l2 * w
    return loss, grad


def fit_weights(X, y, l2=1e-4, steps=3000, lr=0.05):
    """Adam on the softmax log-likelihood; X already standardized."""
    import numpy as np

    w = np.zeros(X.shape[2])
    m = np.zeros_like(w)
    v = np.zeros_like(w)
    for t in range(1, steps + 1):
        loss, g = _loss_grad(w, X, y, l2)
        m = 0.9 * m + 0.1 * g
        v = 0.999 * v + 0.001 * g * g
        w -= lr * (m / (1 - 0.9**t)) / (np.sqrt(v / (1 - 0.999**t)) + 1e-8)
    return w, loss


def evaluate(w, X, y):
    import numpy as np

    logits = X @ w
    logits -= logits.max(axis=1, keepdims=True)
    p = np.exp(logits)
    p /= p.sum(axis=1, keepdims=True)
    n = len(y)
    return {
        "log_loss": float(-np.log(p[np.arange(n), y] + 1e-12).mean()),
        "accuracy": float((p.argmax(axis=1) == y).mean()),
    }


def fit(data, out, l2=1e-4):
    import numpy as np

    d = np.load(data)
    X, y, game = d["X"].astype(np.float64), d["y"], d["game"]
    names = feature_names(X.shape[1])
    flat = X.reshape(-1, X.shape[2])
    mean, std = flat.mean(axis=0), flat.std(axis=0) + 1e-9
    Xs = (X - mean) / std
    test = game % 10 == 0  # hold out a tenth of the games
    w, train_loss = fit_weights(Xs[~test], y[~test], l2)
    report = {"train_log_loss": float(train_loss), **evaluate(w, Xs[test], y[test])}
    # Baseline: points alone.
    vp = [names.index(k) for k in ("vp_public", "vp_hidden")]
    wb, _ = fit_weights(Xs[~test][:, :, vp], y[~test], l2)
    report["points_only"] = evaluate(wb, Xs[test][:, :, vp], y[test])
    report["chance"] = {"log_loss": math.log(X.shape[1])}
    print(json.dumps(report, indent=2))
    raw = w / std  # weights on unstandardized features (offset cancels)
    with open(out, "w") as f:
        json.dump(
            {
                "features": names,
                "weights": dict(zip(names, map(float, raw))),
                "standardized": dict(zip(names, map(float, w))),
                "positions": int(len(y)),
                "report": report,
            },
            f,
            indent=2,
        )


# ===== using it =====
class LearnedValue:
    """value_fn(game, color) = log P(color wins), from fitted weights."""

    def __init__(self, path):
        with open(path) as f:
            doc = json.load(f)
        self.names = doc["features"]
        self.w = [doc["weights"][k] for k in self.names]

    def __call__(self, game, p0_color):
        logits = [sum(x * w for x, w in zip(row, self.w)) for row in table_features(game)]
        top = max(logits)
        me = game.state.colors.index(p0_color)
        return logits[me] - top - math.log(sum(math.exp(l - top) for l in logits))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("games_dir")
    e.add_argument("out")
    e.add_argument("--rate", type=float, default=0.05)
    f = sub.add_parser("fit")
    f.add_argument("data")
    f.add_argument("out")
    f.add_argument("--l2", type=float, default=1e-4)
    args = parser.parse_args()
    if args.cmd == "extract":
        extract(args.games_dir, args.out, args.rate)
    else:
        fit(args.data, args.out, args.l2)


if __name__ == "__main__":
    main()
