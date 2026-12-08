"""Wary trading: judge a trade by how much sooner it lets each side build,
and weigh the partner's gain by how dangerous that partner is.

The plain policy (trade_policy.decide_trade) scores a trade with the bot's
value function. That function hardly notices a card or two in hand, so it
cannot tell a harmless swap from handing a player the one card they are
stuck on (a sheep to someone holding ore and wheat with no sheep income).

Here a hand is worth how soon its owner can afford their next build,
given what they hold, what they produce per round, and their port rates.
A trade's gain for each side is how much it brings that moment forward.

Whether that is worth it depends on what the trade does to the bot's own
chance of winning. Model each player's chance as a softmax of their
strength (points, plus production); a gain g_me for us and g_p for the
partner then helps us when

    g_me * (1 - p_me) > g_p * p_partner

so between equals in a four-player game the partner's gain counts a third
as much as ours (both gain on the other two), while a runaway leader's
counts about fully. On top of that the partner's gain is inflated by
CAUTION, since they know their plans better than our model does, and by
how close they are to winning, steeply, since there one more build can
end the game.
"""

import math

from catanatron.features import build_production_features
from catanatron.models.decks import (
    CITY_COST_FREQDECK,
    DEVELOPMENT_CARD_COST_FREQDECK,
    SETTLEMENT_COST_FREQDECK,
)
from catanatron.models.enums import RESOURCES, SETTLEMENT, Action, ActionType
from catanatron.state_functions import (
    get_player_buildings,
    get_player_freqdeck,
    player_key,
)

ROAD_AND_SETTLEMENT_COST = [2, 2, 1, 1, 0]

#: What each kind of build is worth, roughly in points.
BUILD_WORTH = {"city": 1.0, "settlement": 1.0, "far_settlement": 0.9, "dev_card": 0.4}
#: A build one round later is worth this fraction as much.
DISCOUNT = 0.75
#: Look-ahead horizon, in rounds, and its resolution.
HORIZON_ROUNDS = 12
STEP = 0.25
#: Strength = public points + this many points per card produced per roll.
PRODUCTION_POINTS = 3.0
#: Sharpness of the win-chance softmax, per point of strength.
STRENGTH_SCALE = 1.0
#: Our estimate of the partner's gain is likely low (adverse selection).
CAUTION = 1.5
#: Past (target - 3) points, each point multiplies the partner's gain by
#: NEAR_WIN_BASE: x3 at 8 of 10, x9 at 9, where any help can end the game.
NEAR_WIN_FROM = 3
NEAR_WIN_BASE = 3.0
#: The least gain (in points) worth trading for.
MIN_GAIN = 0.01
#: A partner who agrees to a trade presumably gains from it, whatever our
#: model of their plans says: assume at least this much.
PARTNER_MIN_GAIN = 0.05

_production = build_production_features(True)


def _rates(game, color):
    """Expected cards of each resource per round (every player rolls once)."""
    sample = _production(game, color)
    n = len(game.state.colors)
    return [n * sample[f"EFFECTIVE_P0_{r}_PRODUCTION"] for r in RESOURCES]


def _port_ratios(state, color):
    ports = state.board.get_player_port_resources(color)
    base = 3 if None in ports else 4
    return [2 if r in ports else base for r in RESOURCES]


def _rounds_until(hand, cost, rates, ratios):
    """Rounds until `hand` plus expected income covers `cost`, letting
    surplus go to the bank at the player's port rates. None if not within
    the horizon."""
    t = 0.0
    while t <= HORIZON_ROUNDS:
        missing = spare = 0.0
        for have, need, rate, ratio in zip(hand, cost, rates, ratios):
            held = have + rate * t
            if held < need:
                missing += need - held
            else:
                spare += (held - need) // ratio if t == 0 else (held - need) / ratio
        if missing <= spare + 1e-9:
            return t
        t += STEP
    return None


def _builds(game, color, with_kind=False):
    """(worth, cost) for each build this player could aim for next, or
    (kind, (worth, cost)) with `with_kind`."""
    state = game.state
    key = player_key(state, color)
    builds = []
    if (
        state.player_state[f"{key}_CITIES_AVAILABLE"] > 0
        and get_player_buildings(state, color, SETTLEMENT)
    ):
        builds.append((BUILD_WORTH["city"], CITY_COST_FREQDECK))
    if state.player_state[f"{key}_SETTLEMENTS_AVAILABLE"] > 0:
        if state.board.buildable_node_ids(color):
            builds.append((BUILD_WORTH["settlement"], SETTLEMENT_COST_FREQDECK))
        elif state.player_state[f"{key}_ROADS_AVAILABLE"] > 0:
            builds.append((BUILD_WORTH["far_settlement"], ROAD_AND_SETTLEMENT_COST))
    if state.development_listdeck:
        builds.append((BUILD_WORTH["dev_card"], DEVELOPMENT_CARD_COST_FREQDECK))
    if with_kind:
        return [(_kind_of(cost), (w, cost)) for w, cost in builds]
    return builds


def _kind_of(cost):
    return {
        tuple(CITY_COST_FREQDECK): "city",
        tuple(SETTLEMENT_COST_FREQDECK): "settlement",
        tuple(ROAD_AND_SETTLEMENT_COST): "far_settlement",
        tuple(DEVELOPMENT_CARD_COST_FREQDECK): "dev_card",
    }[tuple(cost)]


def hand_tempo(game, color, hand, rates=None, worth=None):
    """How soon this hand lets `color` build: each build it could aim for,
    discounted by how many rounds away it is, summed (a trade that speeds up
    any of them helps). `rates`: cards per round, if already known; `worth`
    overrides BUILD_WORTH entries."""
    rates = _rates(game, color) if rates is None else rates
    ratios = _port_ratios(game.state, color)
    total = 0.0
    for kind, (base_worth, cost) in _builds(game, color, with_kind=True):
        t = _rounds_until(hand, cost, rates, ratios)
        if t is not None:
            total += (worth or {}).get(kind, base_worth) * DISCOUNT**t
    return total


def tempo_gain(game, color, gives, gets):
    hand = get_player_freqdeck(game.state, color)
    after = [h - g + r for h, g, r in zip(hand, gives, gets)]
    return hand_tempo(game, color, after) - hand_tempo(game, color, hand)


def strength(game, color):
    state = game.state
    vps = state.player_state[f"{player_key(state, color)}_VICTORY_POINTS"]
    per_roll = sum(_rates(game, color)) / len(state.colors)
    return vps + PRODUCTION_POINTS * per_roll


def partner_weight(game, me, partner):
    """How much a unit of the partner's gain costs us, per unit of ours."""
    state = game.state
    scores = {c: math.exp(STRENGTH_SCALE * strength(game, c)) for c in state.colors}
    total = sum(scores.values())
    p_me, p_partner = scores[me] / total, scores[partner] / total
    vps = state.player_state[f"{player_key(state, partner)}_VICTORY_POINTS"]
    near_win = NEAR_WIN_BASE ** max(0, vps - (game.vps_to_win - NEAR_WIN_FROM))
    return CAUTION * near_win * p_partner / (1 - p_me)


def worth_it(game, me, partner, my_gives, my_gets):
    """Whether `me` should swap `my_gives` for `my_gets` with `partner`.
    Returns (ok, margin): margin is our gain minus the weighted partner gain."""
    mine = tempo_gain(game, me, my_gives, my_gets)
    theirs = tempo_gain(game, partner, my_gets, my_gives)
    margin = mine - partner_weight(game, me, partner) * max(theirs, PARTNER_MIN_GAIN)
    return mine >= MIN_GAIN and margin > 0, margin


def decide_trade(game, color, playable_actions):
    """ACCEPT_TRADE or REJECT_TRADE for the offer on the table."""
    reject = next(a for a in playable_actions if a.action_type == ActionType.REJECT_TRADE)
    accept = next(
        (a for a in playable_actions if a.action_type == ActionType.ACCEPT_TRADE), None
    )
    if accept is None:
        return reject
    trade = game.state.current_trade
    offerer = game.state.colors[trade[10]]
    offered, asked = list(trade[:5]), list(trade[5:10])
    ok, _ = worth_it(game, color, offerer, asked, offered)
    return accept if ok else reject


def choose_partner(game, playable_actions):
    """Our offer was accepted: confirm with the acceptee it is safest to
    help, or cancel if helping any of them costs more than we gain."""
    state = game.state
    trade = state.current_trade
    me = state.colors[trade[10]]
    gives, gets = list(trade[:5]), list(trade[5:10])
    best, best_margin = None, 0.0
    for action in playable_actions:
        if action.action_type != ActionType.CONFIRM_TRADE:
            continue
        ok, margin = worth_it(game, me, action.value[10], gives, gets)
        if ok and margin > best_margin:
            best, best_margin = action, margin
    if best is not None:
        return best
    return next(a for a in playable_actions if a.action_type == ActionType.CANCEL_TRADE)


def propose_trade(game, color):
    """An OFFER_TRADE that speeds up our next build, or None. Same shape as
    trade_policy.propose_trade (1 or 2 of a card for 1 of another, once per
    turn, after rolling, only for cards someone holds)."""
    from catanatron.players.trade_policy import can_offer_now

    state = game.state
    if not can_offer_now(state, color):
        return None
    hand = get_player_freqdeck(state, color)
    others_hold = [0] * 5
    for other in state.colors:
        if other != color:
            for i, n in enumerate(get_player_freqdeck(state, other)):
                others_hold[i] += n
    best, best_gain = None, MIN_GAIN
    for give_i in range(5):
        for give_n in (1, 2):
            if hand[give_i] < give_n:
                continue
            for get_i in range(5):
                if get_i == give_i or others_hold[get_i] == 0:
                    continue
                gives, gets = [0] * 5, [0] * 5
                gives[give_i], gets[get_i] = give_n, 1
                gain = tempo_gain(game, color, gives, gets)
                if gain > best_gain:
                    best, best_gain = (*gives, *gets), gain
    if best is None:
        return None
    return Action(color, ActionType.OFFER_TRADE, best)
