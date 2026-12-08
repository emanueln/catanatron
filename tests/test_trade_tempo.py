"""Wary trading: trades judged by build tempo and the partner's strength."""

import pytest

from catanatron.models.enums import Action, ActionType
from catanatron.models.player import Color, SimplePlayer
from catanatron.players import trade_tempo as tt
from catanatron.state_functions import player_key

from tests.test_trade_policy import freqdeck, game_ready_to_trade, give

COLORS = (Color.RED, Color.BLUE, Color.ORANGE, Color.WHITE)


def _table():
    players = [SimplePlayer(c) for c in COLORS]
    game = game_ready_to_trade(players, offerer_index=0)
    return game, game.state.colors[0], game.state.colors[1]


def _set_vps(game, color, vps):
    game.state.player_state[f"{player_key(game.state, color)}_VICTORY_POINTS"] = vps


def test_rounds_until_counts_income_and_bank_trades():
    no_ports = [4] * 5
    settlement = freqdeck(wood=1, brick=1, sheep=1, wheat=1)
    # Already affordable.
    assert tt._rounds_until(settlement, settlement, [0] * 5, no_ports) == 0
    # Missing a wheat, earning half a wheat per round: two rounds.
    hand = freqdeck(wood=1, brick=1, sheep=1)
    assert tt._rounds_until(hand, settlement, freqdeck(wheat=0.5), no_ports) == 2
    # No income and nothing spare: never.
    assert tt._rounds_until(hand, settlement, [0] * 5, no_ports) is None
    # Four spare ore go to the bank for it right now.
    rich = [h + o for h, o in zip(hand, freqdeck(ore=4))]
    assert tt._rounds_until(rich, settlement, [0] * 5, no_ports) == 0


def test_a_card_matters_most_to_whoever_is_stuck_on_it():
    game, _, color = _table()
    state = game.state
    give(state, color, wheat=1, ore=1)  # one sheep short of a dev card
    stuck = tt.tempo_gain(game, color, [0] * 5, freqdeck(sheep=1))
    give(state, color, sheep=1)  # already has it
    spare = tt.tempo_gain(game, color, [0] * 5, freqdeck(sheep=1))
    assert stuck > spare >= 0


def test_equal_partners_count_a_third_and_leaders_far_more():
    game, me, partner = _table()
    for color in COLORS:
        _set_vps(game, color, 2)
    # Strength includes production, which differs by seat; isolate points.
    strength = {c: 2.0 for c in COLORS}
    original = tt.strength
    try:
        tt.strength = lambda g, c: strength[c]
        assert tt.partner_weight(game, me, partner) == pytest.approx(tt.CAUTION / 3)
        strength[partner] = 5.0
        _set_vps(game, partner, 5)
        ahead = tt.partner_weight(game, me, partner)
        strength[partner] = 9.0
        _set_vps(game, partner, 9)
        near_win = tt.partner_weight(game, me, partner)
    finally:
        tt.strength = original
    assert tt.CAUTION / 3 < ahead < near_win
    assert near_win > 3 * ahead  # one build from winning


def _offer_wheat_for_sheep(offerer_vps):
    game, offerer, bot = _table()
    _set_vps(game, offerer, offerer_vps)
    give(game.state, offerer, wheat=1)
    # The bot holds a settlement but for the wheat, plus a spare sheep.
    give(game.state, bot, wood=1, brick=1, sheep=2)
    game.execute(
        Action(offerer, ActionType.OFFER_TRADE, tuple(freqdeck(wheat=1) + freqdeck(sheep=1)))
    )
    return game, bot


def test_accepts_a_good_swap_but_not_from_someone_about_to_win():
    game, bot = _offer_wheat_for_sheep(offerer_vps=2)
    answer = tt.decide_trade(game, bot, game.playable_actions)
    assert answer.action_type == ActionType.ACCEPT_TRADE

    game, bot = _offer_wheat_for_sheep(offerer_vps=9)
    answer = tt.decide_trade(game, bot, game.playable_actions)
    assert answer.action_type == ActionType.REJECT_TRADE
