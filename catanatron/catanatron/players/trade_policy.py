"""How value-based bots trade with other players: answering offers, making
their own, and picking a partner when theirs is accepted.

A tree search cannot judge an offer on its own: accepting only adds the bot
to the list of acceptees, and no cards move until the offering player
confirms. Within a shallow search, ACCEPT and REJECT therefore lead to states
of equal value, and the tie always went to REJECT. Here the bot looks at the
hand it would end up with instead.
"""

from catanatron.models.enums import Action, ActionPrompt, ActionType
from catanatron.state_functions import (
    get_player_freqdeck,
    player_freqdeck_add,
    player_freqdeck_subtract,
    player_has_rolled,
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
#: A bot only proposes a trade worth at least this much to itself: roughly,
#: one that completes part of a settlement or city rather than reshuffling.
MIN_OFFER_GAIN = 10.0
#: With fair trading, how much the bot must gain relative to the offerer
#: when the offerer leads the table or is close to winning.
LEADER_FAIRNESS = 2.0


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


def offerer_gain(game, value_fn) -> float:
    """Value change for the offering player if the trade on the table goes
    through, judged by the same value function from their seat."""
    state = game.state
    trade = state.current_trade
    offerer = state.colors[trade[10]]
    return _gain_if(game, offerer, list(trade[:5]), list(trade[5:10]), value_fn)


def decide_trade(game, color, value_fn, playable_actions, fairness=None):
    """Pick ACCEPT_TRADE or REJECT_TRADE from ``playable_actions``.

    With ``fairness`` set, a trade must also help the bot at least that
    fraction of what it gives the offerer (and LEADER_FAIRNESS times as much
    if the offerer leads or is close to winning), so a player cannot feed
    bots small favours for big ones.
    """
    reject = next(a for a in playable_actions if a.action_type == ActionType.REJECT_TRADE)
    accept = next(
        (a for a in playable_actions if a.action_type == ActionType.ACCEPT_TRADE), None
    )
    if accept is None:  # we do not hold the cards asked for
        return reject

    state = game.state
    offerer = state.colors[state.current_trade[10]]
    offerer_vps = state.player_state[f"{player_key(state, offerer)}_VICTORY_POINTS"]
    near_win = offerer_vps >= game.vps_to_win - LEADER_MARGIN
    threshold = MIN_GAIN_VS_LEADER if near_win else MIN_GAIN
    gain = trade_gain(game, color, value_fn)
    if gain < threshold:
        return reject
    if fairness is not None:
        leads = offerer_vps >= max(
            state.player_state[f"{player_key(state, c)}_VICTORY_POINTS"]
            for c in state.colors
        )
        factor = LEADER_FAIRNESS if (near_win or leads) else fairness
        if gain < factor * offerer_gain(game, value_fn):
            return reject
    return accept


def _gain_if(game, color, gives, gets, value_fn) -> float:
    after = game.copy()
    player_freqdeck_subtract(after.state, color, gives)
    player_freqdeck_add(after.state, color, gets)
    return value_fn(after, color) - value_fn(game, color)


def offered_this_turn(state, color) -> bool:
    """Whether ``color`` already made an offer since the turn began."""
    for record in reversed(state.action_records):
        action = record.action
        if action.action_type == ActionType.END_TURN:
            return False
        if action.action_type == ActionType.OFFER_TRADE and action.color == color:
            return True
    return False


def can_offer_now(state, color) -> bool:
    """After rolling, in a normal turn, and no offer made yet this turn."""
    return not (
        state.current_prompt != ActionPrompt.PLAY_TURN
        or state.is_initial_build_phase
        or state.is_resolving_trade
        or state.is_road_building
        or not player_has_rolled(state, color)
        or offered_this_turn(state, color)
    )


def propose_trade(game, color, value_fn):
    """An OFFER_TRADE worth making right now, or None.

    At most one offer per turn, made after rolling, and only for a swap that
    clearly helps: 1 card for 1, or 2 of a spare card for 1. Asks only for a
    resource someone at the table actually holds.
    """
    state = game.state
    if not can_offer_now(state, color):
        return None

    hand = get_player_freqdeck(state, color)
    others_hold = [0] * 5
    for other in state.colors:
        if other != color:
            for i, n in enumerate(get_player_freqdeck(state, other)):
                others_hold[i] += n

    best, best_gain = None, MIN_OFFER_GAIN
    for give_i in range(5):
        for give_n in (1, 2):
            if hand[give_i] < give_n:
                continue
            for get_i in range(5):
                if get_i == give_i or others_hold[get_i] == 0:
                    continue
                gives = [0] * 5
                gives[give_i] = give_n
                gets = [0] * 5
                gets[get_i] = 1
                gain = _gain_if(game, color, gives, gets, value_fn)
                if gain > best_gain:
                    best, best_gain = (*gives, *gets), gain
    if best is None:
        return None
    return Action(color, ActionType.OFFER_TRADE, best)


def choose_partner(game, playable_actions):
    """Our offer was accepted: trade with whoever is furthest from winning."""
    state = game.state
    confirms = [
        a for a in playable_actions if a.action_type == ActionType.CONFIRM_TRADE
    ]
    if not confirms:
        return next(
            a for a in playable_actions if a.action_type == ActionType.CANCEL_TRADE
        )

    def partner_vps(action):
        partner = action.value[10]
        return state.player_state[f"{player_key(state, partner)}_VICTORY_POINTS"]

    return min(confirms, key=partner_vps)


def decide_trading(game, color, value_fn, playable_actions, fairness=None, wary=False):
    """The trade-related decision for this moment, or None to play normally.

    ``wary`` judges trades with players by build tempo and the partner's
    strength (see trade_tempo) instead of the value function."""
    prompt = game.state.current_prompt
    if prompt == ActionPrompt.DECIDE_TRADE:
        if wary:
            from catanatron.players import trade_tempo

            return trade_tempo.decide_trade(game, color, playable_actions)
        return decide_trade(game, color, value_fn, playable_actions, fairness=fairness)
    if prompt == ActionPrompt.DECIDE_ACCEPTEES:
        if wary:
            from catanatron.players import trade_tempo

            return trade_tempo.choose_partner(game, playable_actions)
        return choose_partner(game, playable_actions)
    if prompt == ActionPrompt.PLAY_TURN:
        if wary:
            from catanatron.players import trade_tempo

            return trade_tempo.propose_trade(game, color)
        return propose_trade(game, color, value_fn)
    return None
