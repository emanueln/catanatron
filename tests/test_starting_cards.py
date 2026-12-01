"""Starting resources: the second settlement pays out; as a house rule, both do."""

from collections import Counter

from catanatron.game import Game
from catanatron.models.enums import ActionType
from catanatron.models.player import Color, RandomPlayer
from catanatron.state_functions import get_player_freqdeck
from catanatron.models.enums import RESOURCES


def play_setup(**options):
    players = [RandomPlayer(c) for c in (Color.RED, Color.BLUE, Color.ORANGE, Color.WHITE)]
    game = Game(players, seed=3, **options)
    settlements = {c: [] for c in game.state.colors}
    while game.state.is_initial_build_phase:
        record = game.play_tick()
        if record.action.action_type == ActionType.BUILD_SETTLEMENT:
            settlements[record.action.color].append(record)
    return game, settlements


def borders(game, node_id):
    return Counter(
        t.resource for t in game.state.board.map.adjacent_tiles[node_id] if t.resource
    )


def hand(game, color):
    return Counter(
        {r: n for r, n in zip(RESOURCES, get_player_freqdeck(game.state, color)) if n}
    )


def test_only_the_second_settlement_pays_by_default():
    game, settlements = play_setup()
    for color, (first, second) in settlements.items():
        assert first.result is None
        assert Counter(second.result) == borders(game, second.action.value)
        assert hand(game, color) == borders(game, second.action.value)


def test_house_rule_pays_out_both_settlements():
    game, settlements = play_setup(starting_cards_from_both=True)
    for color, (first, second) in settlements.items():
        assert Counter(first.result) == borders(game, first.action.value)
        assert Counter(second.result) == borders(game, second.action.value)
        assert hand(game, color) == borders(game, first.action.value) + borders(
            game, second.action.value
        )
    # Every card handed out came from the bank.
    dealt = sum(sum(get_player_freqdeck(game.state, c)) for c in game.state.colors)
    assert sum(game.state.resource_freqdeck) == 19 * 5 - dealt
