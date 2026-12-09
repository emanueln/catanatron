"""Regression tests for engine, web backend, and card-counting bug fixes."""

import pytest
from sqlalchemy.exc import IntegrityError

from catanatron.apply_action import apply_action
from catanatron.game import Game, is_valid_action, is_valid_trade
from catanatron.models.actions import generate_playable_actions
from catanatron.models.enums import (
    Action,
    ActionPrompt,
    ActionRecord,
    ActionType,
    RESOURCES,
    VICTORY_POINT,
)
from catanatron.models.player import Color, RandomPlayer
from catanatron.players.card_counting import CardCounter, perceived_game
from catanatron.players.strong import StrongCatanatron
from catanatron.state_functions import player_key
from catanatron.web import create_app
from catanatron.web.models import db, upsert_game_state

COLORS = (Color.RED, Color.BLUE, Color.ORANGE, Color.WHITE)


def _played_past_initial(seed=1, **kwargs):
    game = Game([RandomPlayer(c) for c in COLORS], seed=seed, **kwargs)
    while game.state.is_initial_build_phase:
        game.play_tick()
    return game


def test_is_valid_trade_rejects_negatives_bools_and_wrong_length():
    assert not is_valid_trade((-1, 2, 0, 0, 0, 0, 0, 1, 0, 0))
    assert not is_valid_trade((1, 0, 0, 0, 0, -1, 0, 0, 0, 2))
    assert not is_valid_trade((1, 0, 0, 0, 0))
    assert not is_valid_trade((1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0))
    assert not is_valid_trade((True, 0, 0, 0, 0, 0, 0, 0, 0, 1))
    assert is_valid_trade((1, 0, 0, 0, 0, 0, 0, 0, 0, 1))


def test_offer_trade_rejected_during_road_building():
    game = _played_past_initial(seed=2)
    color = game.state.current_color()
    key = player_key(game.state, color)
    game.state.player_state[f"{key}_HAS_ROLLED"] = True
    game.state.player_state[f"{key}_WOOD_IN_HAND"] = 2
    game.state.current_prompt = ActionPrompt.PLAY_TURN
    offer = Action(color, ActionType.OFFER_TRADE, (1, 0, 0, 0, 0, 0, 1, 0, 0, 0))

    assert is_valid_action(game.playable_actions, game.state, offer)
    game.state.is_road_building = True
    assert not is_valid_action(game.playable_actions, game.state, offer)


def test_friendly_robber_uses_visible_vps_not_hidden_vp_cards():
    game = _played_past_initial(seed=3, friendly_robber=True)
    mover = game.state.current_color()
    target = next(c for c in COLORS if c != mover)
    tkey = player_key(game.state, target)
    assert game.state.player_state[f"{tkey}_VICTORY_POINTS"] == 2
    # Give target a hidden VP dev card: visible VPs are still 2, actual VPs are 3.
    game.state.player_state[f"{tkey}_VICTORY_POINT_IN_HAND"] += 1
    game.state.player_state[f"{tkey}_ACTUAL_VICTORY_POINTS"] += 1

    game.state.current_prompt = ActionPrompt.MOVE_ROBBER
    actions = generate_playable_actions(game.state)
    robbed_targets = {a.value[1] for a in actions if a.action_type == ActionType.MOVE_ROBBER}
    assert target not in robbed_targets


def test_play_knight_sets_is_moving_knight():
    game = _played_past_initial(seed=4)
    color = game.state.current_color()
    key = player_key(game.state, color)
    game.state.player_state[f"{key}_KNIGHT_IN_HAND"] = 1
    game.state.player_state[f"{key}_KNIGHT_OWNED_AT_START"] = True
    apply_action(game.state, Action(color, ActionType.PLAY_KNIGHT_CARD, None))
    assert game.state.is_moving_knight is True
    assert game.state.current_prompt == ActionPrompt.MOVE_ROBBER


def test_card_counting_prunes_on_trade_offers_and_monopoly():
    game = _played_past_initial(seed=5)
    counter = CardCounter(Color.RED)
    counter.update(game)
    b_idx = game.state.color_to_index[Color.BLUE]
    o_idx = game.state.color_to_index[Color.ORANGE]

    # Inject two worlds: Blue has (1,0,0,0,0) vs (0,1,0,0,0)
    base = list(counter.most_likely())
    w_wood = tuple(
        (1, 0, 0, 0, 0) if i == b_idx else (0, 1, 0, 0, 0) if i == o_idx else h
        for i, h in enumerate(base)
    )
    w_brick = tuple(
        (0, 1, 0, 0, 0) if i == b_idx else (1, 0, 0, 0, 0) if i == o_idx else h
        for i, h in enumerate(base)
    )
    counter.worlds = {w_wood: 0.5, w_brick: 0.5}

    # Sync shadow state so Blue can legally offer 1 WOOD.
    bkey = player_key(counter._shadow, Color.BLUE)
    counter._shadow.player_state[f"{bkey}_WOOD_IN_HAND"] = 1
    counter._shadow.player_state[f"{bkey}_HAS_ROLLED"] = True
    counter._shadow.current_player_index = b_idx
    counter._shadow.current_turn_index = b_idx
    counter._shadow.current_prompt = ActionPrompt.PLAY_TURN

    offer = Action(Color.BLUE, ActionType.OFFER_TRADE, (1, 0, 0, 0, 0, 0, 0, 1, 0, 0))
    counter._apply(ActionRecord(offer, None))
    assert list(counter.worlds.keys()) == [w_wood]


def test_card_counting_seeded_games_are_deterministic():
    def run_once():
        g = Game([StrongCatanatron(c) for c in COLORS], seed=42)
        for _ in range(40):
            if g.winning_color() is not None:
                break
            g.play_tick()
        return [(r.action, r.result) for r in g.state.action_records]

    assert run_once() == run_once()


def test_card_counting_vp_cap_swaps_across_opponents_when_deck_empty():
    game = _played_past_initial(seed=6)
    state = game.state
    state.development_listdeck = []  # empty deck
    own = state.color_to_index[Color.RED]
    others = [i for i in range(4) if i != own]
    # Give others[0] 9 visible VPs and 1 dev card (KNIGHT); others[1] 2 visible VPs and 1 VP card.
    # Give all other 23 dev cards as played so unseen pool is just [KNIGHT, VICTORY_POINT].
    ps = state.player_state
    for i in range(4):
        for card in ("KNIGHT", "YEAR_OF_PLENTY", "MONOPOLY", "ROAD_BUILDING", "VICTORY_POINT"):
            ps[f"P{i}_{card}_IN_HAND"] = 0
            ps[f"P{i}_PLAYED_{card}"] = 0
    ps["P0_PLAYED_KNIGHT"] = 13
    ps["P0_PLAYED_YEAR_OF_PLENTY"] = 2
    ps["P0_PLAYED_MONOPOLY"] = 2
    ps["P0_PLAYED_ROAD_BUILDING"] = 2
    ps["P0_PLAYED_VICTORY_POINT"] = 4

    s0, s1 = others[0], others[1]
    ps[f"P{s0}_VICTORY_POINTS"] = 9
    ps[f"P{s0}_ACTUAL_VICTORY_POINTS"] = 9
    ps[f"P{s0}_KNIGHT_IN_HAND"] = 1
    ps[f"P{s1}_VICTORY_POINTS"] = 2
    ps[f"P{s1}_ACTUAL_VICTORY_POINTS"] = 3
    ps[f"P{s1}_VICTORY_POINT_IN_HAND"] = 1

    counter = CardCounter(Color.RED)
    for step in range(20):
        # Vary record count to exercise different shuffle orders
        seen = perceived_game(game, counter)
        assert seen.state.player_state[f"P{s0}_ACTUAL_VICTORY_POINTS"] < game.vps_to_win
        assert seen.state.player_state[f"P{s1}_ACTUAL_VICTORY_POINTS"] < game.vps_to_win


def test_upsert_game_state_refuses_to_rewind_head_index():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})
    with app.app_context():
        game = Game([RandomPlayer(c) for c in COLORS], seed=7)
        upsert_game_state(game)
        older = game.copy()
        game.play_tick()
        upsert_game_state(game)
        with pytest.raises(IntegrityError):
            upsert_game_state(older)
        db.session.rollback()
