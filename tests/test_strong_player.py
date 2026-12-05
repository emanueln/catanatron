"""The stronger Catanatron: leader-aware robber, fair trades, stock parity."""

from unittest.mock import patch

import pytest

from catanatron.game import Game
from catanatron.models.enums import (
    CITY,
    RESOURCES,
    SETTLEMENT,
    Action,
    ActionPrompt,
    ActionType,
)
from catanatron.models.map import number_probability
from catanatron.models.player import Color, SimplePlayer
from catanatron.players.strong import (
    StrongCatanatron,
    StrongParams,
    _number_spread,
    _production,
    _scarcity_weights,
    strong_value_fn,
    variants,
)
from catanatron.players.trade_policy import decide_trade
from catanatron.players.value import DEFAULT_WEIGHTS, base_fn
from catanatron.state_functions import get_player_buildings, player_key
from catanatron.web.players import Catanatron

from tests.test_trade_policy import clear_hand, freqdeck, game_ready_to_trade, give

COLORS = (Color.RED, Color.BLUE, Color.ORANGE, Color.WHITE)


def test_stock_variant_scores_exactly_like_catanatron():
    stock, plain = strong_value_fn(variants()["S_STOCK"].strong), base_fn()
    game = Game([Catanatron(c) for c in COLORS], seed=4)
    for _ in range(300):
        if game.winning_color() is not None:
            break
        game.play_tick()
        for color in game.state.colors:
            assert stock(game, color) == plain(game, color)


def _counting_value_fn(scores):
    """A stand-in value function: each color values its hand by `scores`."""

    def fn(game, color):
        hand = [
            game.state.player_state[f"{player_key(game.state, color)}_{r}_IN_HAND"]
            for r in ("WOOD", "BRICK", "SHEEP", "WHEAT", "ORE")
        ]
        return float(sum(w * n for w, n in zip(scores[color], hand)))

    return fn


def _offer_on_table(offerer_vps=2):
    players = [SimplePlayer(Color.RED), SimplePlayer(Color.BLUE)]
    game = Game(players, seed=1)
    game = game_ready_to_trade(players, offerer_index=game.state.colors.index(Color.RED))
    game.state.player_state[f"{player_key(game.state, Color.RED)}_VICTORY_POINTS"] = (
        offerer_vps
    )
    give(game.state, Color.RED, ore=2)
    give(game.state, Color.BLUE, brick=1)
    # RED gives 2 ore for 1 brick.
    game.execute(
        Action(Color.RED, ActionType.OFFER_TRADE, tuple(freqdeck(ore=2) + freqdeck(brick=1)))
    )
    return game


def test_fair_trading_refuses_deals_that_help_the_offerer_more():
    game = _offer_on_table()
    # BLUE gains a card (+1); RED values brick at 10 per card (+10 - 2).
    fn = _counting_value_fn(
        {Color.BLUE: [1, 1, 1, 1, 1], Color.RED: [1, 10, 1, 1, 1]}
    )
    answer = lambda fair: decide_trade(game, Color.BLUE, fn, game.playable_actions, fairness=fair)
    assert answer(None).action_type == ActionType.ACCEPT_TRADE
    assert answer(1.0).action_type == ActionType.REJECT_TRADE


def test_fair_trading_asks_twice_as_much_from_the_leader():
    # RED gives 2 ore for 1 brick. BLUE values ore at 3 and brick at 0: +6.
    # RED values brick at 4 and ore at 1: +2.
    fn = _counting_value_fn({Color.BLUE: [1, 0, 1, 1, 3], Color.RED: [1, 4, 1, 1, 1]})
    for offerer_vps in (2, 5):  # behind, then leading the table
        game = _offer_on_table(offerer_vps)
        answer = decide_trade(game, Color.BLUE, fn, game.playable_actions, fairness=1.0)
        assert answer.action_type == ActionType.ACCEPT_TRADE  # 6 >= 2, and 6 >= 2 x 2

    # Now the brick is worth 10 to RED: +8. Fine from a trailing player only
    # if BLUE gains at least as much (it does not), never from the leader.
    fn = _counting_value_fn({Color.BLUE: [1, 0, 1, 1, 3], Color.RED: [1, 10, 1, 1, 1]})
    game = _offer_on_table(offerer_vps=5)
    answer = decide_trade(game, Color.BLUE, fn, game.playable_actions, fairness=1.0)
    assert answer.action_type == ActionType.REJECT_TRADE  # 6 < 2 x 8


def test_robber_goes_after_the_points_leader():
    bot = StrongCatanatron(Color.RED)
    others = [SimplePlayer(c) for c in COLORS[1:]]
    game = Game([bot] + others, seed=2)
    seat = game.state.colors.index(Color.RED)
    seven = Action(Color.RED, ActionType.ROLL, None)
    with patch("catanatron.apply_action.roll_dice", return_value=(3, 4)):
        while seven not in game.playable_actions:
            game.play_tick()
        # Nobody discards, and the leader has something to steal.
        for color in game.state.colors:
            clear_hand(game.state, color)
        leader = next(c for c in game.state.colors if c != Color.RED and c != game.state.colors[(seat + 1) % 4])
        give(game.state, leader, wheat=2)
        game.state.player_state[f"{player_key(game.state, leader)}_VICTORY_POINTS"] = 6
        game.execute(seven)
    assert game.state.current_prompt == ActionPrompt.MOVE_ROBBER

    (action,) = [
        a for a in bot.get_actions(game) if a.action_type == ActionType.MOVE_ROBBER
    ]
    coordinate, victim = action.value[0], action.value[1]
    leader_tiles = set()
    for node in get_player_buildings(game.state, leader, SETTLEMENT) + get_player_buildings(
        game.state, leader, CITY
    ):
        leader_tiles.update(game.state.board.map.adjacent_tiles[node])
    assert game.state.board.map.tiles[coordinate] in leader_tiles
    assert victim == leader


# --- Human-strategy terms -------------------------------------------------


def _first_settlement(node_filter):
    """A fresh 2-player game where the first player has built one initial
    settlement on the first buildable node passing `node_filter`."""
    game = Game([SimplePlayer(Color.RED), SimplePlayer(Color.BLUE)], seed=3)
    color = game.state.current_color()
    node = next(
        a.value
        for a in game.playable_actions
        if a.action_type == ActionType.BUILD_SETTLEMENT and node_filter(game, a.value)
    )
    game.execute(Action(color, ActionType.BUILD_SETTLEMENT, node))
    return game, color


def test_hidden_victory_points_count_toward_the_score():
    game, color = _first_settlement(lambda g, n: True)
    key = player_key(game.state, color)
    public = strong_value_fn(StrongParams(hidden_vps=0.0))(game, color)
    game.state.player_state[f"{key}_ACTUAL_VICTORY_POINTS"] += 1  # a VP card
    assert strong_value_fn(StrongParams(hidden_vps=0.0))(game, color) == public
    counted = strong_value_fn(StrongParams(hidden_vps=1.0))(game, color)
    assert counted - public == pytest.approx(DEFAULT_WEIGHTS["public_vps"], rel=1e-9)


def test_a_three_to_one_port_is_worth_a_share_of_production():
    on_port = lambda g, n: n in g.state.board.map.port_nodes[None] and any(
        t.resource for t in g.state.board.map.adjacent_tiles[n]
    )
    game, color = _first_settlement(on_port)
    produced = sum(
        _production(game, color)[f"EFFECTIVE_P0_{r}_PRODUCTION"] for r in RESOURCES
    )
    without = strong_value_fn(StrongParams())(game, color)
    with_port = strong_value_fn(StrongParams(port_3to1=0.1))(game, color)
    assert produced > 0
    assert with_port - without == pytest.approx(
        0.1 * produced * DEFAULT_WEIGHTS["production"], rel=1e-6
    )


def test_scarce_resources_weigh_more():
    game = Game([SimplePlayer(Color.RED), SimplePlayer(Color.BLUE)], seed=3)
    board_map = game.state.board.map
    totals = {r: 0.0 for r in RESOURCES}
    for tile in board_map.land_tiles.values():
        if tile.resource:
            totals[tile.resource] += number_probability(tile.number)
    weights = _scarcity_weights(board_map, 1.0)
    assert sum(weights.values()) / len(weights) == pytest.approx(1.0)
    assert max(weights, key=weights.get) == min(totals, key=totals.get)
    assert min(weights, key=weights.get) == max(totals, key=totals.get)


def test_number_spread_counts_each_number_once():
    game, color = _first_settlement(
        lambda g, n: len([t for t in g.state.board.map.adjacent_tiles[n] if t.resource]) == 3
    )
    (node,) = get_player_buildings(game.state, color, SETTLEMENT)
    numbers = {t.number for t in game.state.board.map.adjacent_tiles[node] if t.resource}
    assert _number_spread(game.state, color) == pytest.approx(
        sum(number_probability(n) for n in numbers)
    )


# --- Planning terms -------------------------------------------------------


def _after_setup(seed=5):
    game = Game([SimplePlayer(c) for c in COLORS], seed=seed)
    while game.state.is_initial_build_phase:
        game.play_tick()
    return game


def test_best_target_counts_spots_buildable_now_at_full_value():
    from catanatron.players.strong import _best_target

    game = _after_setup()
    state = game.state
    color = state.colors[0]
    board_map = state.board.map
    now = [sum(board_map.node_production[n].values()) for n in state.board.buildable_node_ids(color)]
    # With no credit for spots further away, only spots buildable now count.
    assert _best_target(state, color, None, 0.0) == pytest.approx(max(now, default=0.0))
    # Spots further away can only add.
    assert _best_target(state, color, None, 0.6) >= _best_target(state, color, None, 0.0)


def test_longest_road_race_credits_closing_in_on_the_title():
    game = _after_setup()
    state = game.state
    color = state.colors[0]
    key = player_key(state, color)
    state.player_state[f"{key}_LONGEST_ROAD_LENGTH"] = 4  # one road from the title
    plain = strong_value_fn(StrongParams())(game, color)
    racing = strong_value_fn(StrongParams(lr_race=0.3))(game, color)
    assert racing - plain == pytest.approx(0.3 * 2 * 0.6 * DEFAULT_WEIGHTS["public_vps"], rel=1e-6)


def test_tempo_values_a_hand_that_is_one_card_from_a_settlement():
    game = _after_setup()
    state = game.state
    color = state.colors[0]
    clear_hand(state, color)
    give(state, color, wood=1, brick=1, sheep=1)
    without = strong_value_fn(StrongParams(tempo=0.2))(game, color)
    give(state, color, wheat=1)
    complete = strong_value_fn(StrongParams(tempo=0.2))(game, color)
    assert complete > without



def test_denial_counts_where_an_opponent_can_expand():
    from catanatron.game import Game
    from catanatron.models.player import Color, RandomPlayer
    from catanatron.players.strong import (
        StrongParams,
        _best_target,
        _port_bonus,
        _production,
        strong_value_fn,
    )

    game = Game([RandomPlayer(c) for c in (Color.RED, Color.BLUE)], seed=3)
    while game.state.is_initial_build_phase:
        game.play_tick()
    state = game.state
    me, enemy = state.colors

    target = _best_target(state, enemy, None, 0.6)
    assert target > 0  # after setup, open spots are within reach
    bonus = _port_bonus(state, enemy, _production(game, me), "P1", 10.0)
    assert _best_target(state, enemy, None, 0.6, bonus) >= target

    base = strong_value_fn(StrongParams())(game, me)
    denied = strong_value_fn(StrongParams(deny=1.0))(game, me)
    assert denied < base  # the opponent's best spot counts against us
