"""The stronger Catanatron: leader-aware robber, fair trades, stock parity."""

from unittest.mock import patch

from catanatron.game import Game
from catanatron.models.enums import Action, ActionPrompt, ActionType, CITY, SETTLEMENT
from catanatron.models.player import Color, SimplePlayer
from catanatron.players.strong import StrongCatanatron, strong_value_fn, variants
from catanatron.players.trade_policy import decide_trade
from catanatron.players.value import base_fn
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
