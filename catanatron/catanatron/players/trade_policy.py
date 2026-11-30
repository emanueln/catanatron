"""How value-based bots answer a player-to-player trade offer.

A tree search cannot judge an offer on its own: accepting only adds the bot
to the list of acceptees, and no cards move until the offering player
confirms. Within a shallow search, ACCEPT and REJECT therefore lead to states
of equal value, and the tie always went to REJECT. Here the bot looks at the
hand it would end up with instead.
"""

from catanatron.models.enums import ActionPrompt, ActionType
from catanatron.state_functions import (
    player_freqdeck_add,
    player_freqdeck_subtract,
    player_key,
)

#: The least improvement (in value-function units) worth accepting for.
#: Hand-only features dominate the difference: +1 per extra card, roughly
#: +12 for a card that completes part of a settlement or city, -5 for going
#: over the discard limit. A plain 1-for-1 swap of cards the bot does not need
#: scores 0 and is declined.
MIN_GAIN = 1.0
#: Against a player close to winning, only accept clearly good deals.
MIN_GAIN_VS_LEADER = 10.0
#: "Close to winning" means within this many points of the target.
LEADER_MARGIN = 2


def is_deciding_trade(game) -> bool:
    return game.state.current_prompt == ActionPrompt.DECIDE_TRADE


def trade_gain(game, color, value_fn) -> float:
    """Value change for ``color`` if the trade on the table goes through."""
    trade = game.state.current_trade
    offered, asked = list(trade[:5]), list(trade[5:10])
    after = game.copy()
    # The offering player gives `offered` and receives `asked`; we do the reverse.
    player_freqdeck_subtract(after.state, color, asked)
    player_freqdeck_add(after.state, color, offered)
    return value_fn(after, color) - value_fn(game, color)


def decide_trade(game, color, value_fn, playable_actions):
    """Pick ACCEPT_TRADE or REJECT_TRADE from ``playable_actions``."""
    reject = next(a for a in playable_actions if a.action_type == ActionType.REJECT_TRADE)
    accept = next(
        (a for a in playable_actions if a.action_type == ActionType.ACCEPT_TRADE), None
    )
    if accept is None:  # we do not hold the cards asked for
        return reject

    state = game.state
    offerer = state.colors[state.current_trade[10]]
    offerer_vps = state.player_state[f"{player_key(state, offerer)}_VICTORY_POINTS"]
    threshold = (
        MIN_GAIN_VS_LEADER
        if offerer_vps >= game.vps_to_win - LEADER_MARGIN
        else MIN_GAIN
    )
    return accept if trade_gain(game, color, value_fn) >= threshold else reject
