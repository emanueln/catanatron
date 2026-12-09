"""The search's chance nodes: each branch must really be its outcome."""

import pytest

from catanatron.game import Game
from catanatron.models.enums import Action, ActionPrompt, ActionType
from catanatron.models.player import Color, RandomPlayer
from catanatron.players.tree_search_utils import execute_spectrum
from catanatron.state_functions import player_key

COLORS = (Color.RED, Color.BLUE, Color.ORANGE, Color.WHITE)


def _game_at_roll():
    game = Game([RandomPlayer(c) for c in COLORS], seed=7)
    while game.state.is_initial_build_phase or not any(
        a.action_type == ActionType.ROLL for a in game.playable_actions
    ):
        game.play_tick()
    return game


def test_roll_branches_show_each_sum_and_leave_the_dice_alone():
    game = _game_at_roll()
    roll = next(a for a in game.playable_actions if a.action_type == ActionType.ROLL)
    rng = game.state.random.getstate()
    outcomes = execute_spectrum(game, roll)
    sums = [sum(g.state.action_records[-1].result) for g, _ in outcomes]
    assert sums == list(range(2, 13))
    assert sum(p for _, p in outcomes) == pytest.approx(1.0)
    assert game.state.random.getstate() == rng  # searching drew no real dice


def test_dev_card_branches_do_not_peek_at_the_deck():
    game = _game_at_roll()
    color = game.state.current_color()
    game.execute(next(a for a in game.playable_actions if a.action_type == ActionType.ROLL))
    while game.state.current_color() != color or game.state.current_prompt != ActionPrompt.PLAY_TURN:
        game.play_tick()
    key = player_key(game.state, color)
    for resource in ("SHEEP", "WHEAT", "ORE"):
        game.state.player_state[f"{key}_{resource}_IN_HAND"] += 1

    top = game.state.development_listdeck[-1]
    outcomes = execute_spectrum(game, Action(color, ActionType.BUY_DEVELOPMENT_CARD, None))
    drawn = {g.state.action_records[-1].result: p for g, p in outcomes}
    assert len(drawn) == 5  # every kind of card, not just the real top one
    assert sum(drawn.values()) == pytest.approx(1.0)
    for card, (g, _) in zip(drawn, outcomes):
        assert g.state.player_state[f"{key}_{card}_IN_HAND"] >= 1
    assert game.state.development_listdeck[-1] == top  # untouched


def test_old_behaviour_is_still_available_for_comparison():
    game = _game_at_roll()
    roll = next(a for a in game.playable_actions if a.action_type == ActionType.ROLL)
    sums = [sum(g.state.action_records[-1].result) for g, _ in execute_spectrum(game, roll, exact=False)]
    assert sums != list(range(2, 13))


def test_move_robber_branches_weight_by_victim_hand_and_move_robber():
    game = _game_at_roll()
    color = game.state.current_color()
    victim = next(c for c in COLORS if c != color)
    vkey = player_key(game.state, victim)
    for r in ("WOOD", "BRICK", "SHEEP", "WHEAT", "ORE"):
        game.state.player_state[f"{vkey}_{r}_IN_HAND"] = 0
    game.state.player_state[f"{vkey}_WOOD_IN_HAND"] = 3
    game.state.player_state[f"{vkey}_ORE_IN_HAND"] = 1

    # Put game in MOVE_ROBBER prompt on a tile bordered by victim.
    game.state.current_prompt = ActionPrompt.MOVE_ROBBER
    tile_coord = next(
        coord
        for coord, tile in game.state.board.map.land_tiles.items()
        if coord != game.state.board.robber_coordinate
        and any(
            game.state.board.buildings.get(nid, (None,))[0] == victim
            for nid in tile.nodes.values()
        )
    )
    action = Action(color, ActionType.MOVE_ROBBER, (tile_coord, victim))
    outcomes = execute_spectrum(game, action)
    by_card = {g.state.action_records[-1].result: (g, p) for g, p in outcomes}
    assert set(by_card) == {"WOOD", "ORE"}
    assert by_card["WOOD"][1] == pytest.approx(0.75)
    assert by_card["ORE"][1] == pytest.approx(0.25)
    for g, _ in outcomes:
        assert g.state.board.robber_coordinate == tile_coord
        assert g.state.current_prompt == ActionPrompt.PLAY_TURN
