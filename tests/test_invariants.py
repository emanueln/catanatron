import pytest

from catanatron.fuzz import run_seed
from catanatron.game import Game
from catanatron.models.board import STATIC_GRAPH
from catanatron.invariants import check_action, check_invariants
from catanatron.models.enums import Action, ActionType
from catanatron.models.player import Color, RandomPlayer


def played_game(seed=3, ticks=600):
    game = Game(
        [RandomPlayer(c) for c in (Color.RED, Color.BLUE, Color.WHITE)], seed=seed
    )
    for _ in range(ticks):
        if game.winning_color() is not None:
            break
        game.play_tick()
    return game


@pytest.mark.parametrize("seed", range(12))
def test_fuzzed_games_keep_the_rules(seed):
    assert run_seed(seed) is None


def test_sound_game_passes():
    assert check_invariants(played_game()) == []


def test_flags_a_lost_resource_card():
    game = played_game()
    game.state.resource_freqdeck[0] -= 1
    assert any("WOOD total" in p for p in check_invariants(game))


def test_flags_a_wrong_longest_road_holder():
    game = played_game()
    key = "P0"
    game.state.player_state[f"{key}_HAS_ROAD"] = not game.state.player_state[
        f"{key}_HAS_ROAD"
    ]
    problems = check_invariants(game)
    assert any("Longest Road" in p or "VPs" in p for p in problems)


def test_flags_points_that_dont_add_up():
    game = played_game()
    game.state.player_state["P1_VICTORY_POINTS"] += 1
    assert any("visible VPs" in p for p in check_invariants(game))


def test_flags_a_missing_road_piece():
    game = played_game()
    game.state.player_state["P2_ROADS_AVAILABLE"] -= 1
    assert any("roads" in p for p in check_invariants(game))


def test_flags_a_road_through_an_opponent_settlement():
    game = Game([RandomPlayer(Color.RED), RandomPlayer(Color.BLUE)], seed=1)
    board = game.state.board
    board.buildings[0] = (Color.RED, "SETTLEMENT")
    board.roads[(0, 1)] = board.roads[(1, 0)] = Color.RED
    board.buildings[1] = (Color.BLUE, "SETTLEMENT")
    past_blue = next(n for n in STATIC_GRAPH.neighbors(1) if n != 0)
    through = Action(Color.RED, ActionType.BUILD_ROAD, (1, past_blue))
    assert check_action(game, through)
    beside_red = next(n for n in STATIC_GRAPH.neighbors(0) if n != 1)
    legal = Action(Color.RED, ActionType.BUILD_ROAD, (0, beside_red))
    assert check_action(game, legal) == []
