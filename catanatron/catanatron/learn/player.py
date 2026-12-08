"""Catanatron+ playing with a learned value function (catanatron.learn.model).

Everything else (search, robber targeting, wary trading) is Catanatron+'s;
only how a position is scored changes: log P(this bot wins).
"""

import functools
import os
from dataclasses import dataclass

from catanatron.learn.model import LearnedValue
from catanatron.players.strong import StrongCatanatron

DEFAULT_WEIGHTS = os.path.join(os.path.dirname(__file__), "weights.json")


@functools.lru_cache(maxsize=8)
def _load(path):
    return LearnedValue(path)


def learned_variant(name, path=None, depth=2, opening=False):
    """opening=True: score opening placements with Catanatron+'s hand-tuned
    function, the learned one afterwards."""
    path = path or os.environ.get("CATANATRON_LEARNED", DEFAULT_WEIGHTS)
    params_cls = dataclass(frozen=True)(
        type(
            "Params",
            (StrongCatanatron.Params,),
            {"__annotations__": {"depth": int}, "depth": depth},
        )
    )

    def value_function(self, game, p0_color):
        if opening and game.state.is_initial_build_phase:
            return StrongCatanatron.value_function(self, game, p0_color)
        return _load(path)(game, p0_color)

    return type(
        name,
        (StrongCatanatron,),
        {"Params": params_cls, "value_function": value_function, "LABEL": name},
    )


# Measured (1200 games, depth 2 vs 3x CATANATRON, seed 80000; the hand-tuned
# D_BASE scores 59.1% there): L_2 22.7%, LO_2 40.2%. Fit on 20,000 self-play
# games (500k positions): held-out log-loss 1.023 vs 1.178 for points alone.
# It predicts the winner well but chooses moves worse: off.
def variants():
    return {
        "L_2": learned_variant("L_2", depth=2),
        "L_3": learned_variant("L_3", depth=3),
        "LO_2": learned_variant("LO_2", depth=2, opening=True),
    }
