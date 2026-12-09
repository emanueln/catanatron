import pytest

from catanatron.game import Game
from catanatron.models.enums import RESOURCES, ActionType
from catanatron.models.player import Color, RandomPlayer
from catanatron.players.card_counting import CardCounter, perceived_game
from catanatron.players.value import ValueFunctionPlayer

COLORS = (Color.RED, Color.BLUE, Color.ORANGE, Color.WHITE)


def true_hands(game):
    ps = game.state.player_state
    return tuple(
        tuple(ps[f"P{i}_{r}_IN_HAND"] for r in RESOURCES)
        for i in range(len(game.state.colors))
    )


@pytest.mark.parametrize("seed", range(6))
def test_truth_is_always_a_possibility(seed):
    # Value-function bots trade with each other, so player trades are covered.
    players = [RandomPlayer(COLORS[0]), ValueFunctionPlayer(COLORS[1])] + [
        RandomPlayer(c) for c in COLORS[2:]
    ]
    game = Game(players, seed=seed)
    counters = [CardCounter(c) for c in COLORS]
    for _ in range(1500):
        if game.winning_color() is not None:
            break
        game.play_tick()
        truth = true_hands(game)
        for counter in counters:
            counter.update(game)
            assert truth in counter.worlds
            own = game.state.color_to_index[counter.color]
            # Every combination agrees on what this seat holds, and on
            # everyone's hand size.
            for world in counter.worlds:
                assert world[own] == truth[own]
                assert [sum(h) for h in world] == [sum(h) for h in truth]
            assert counter.contradictions == 0


def test_certain_until_a_steal_it_did_not_see():
    game = Game([RandomPlayer(c) for c in COLORS], seed=11)
    counter = CardCounter(COLORS[0])
    while game.winning_color() is None:
        record = game.play_tick()
        counter.update(game)
        action = record.action
        unseen = (
            action.action_type == ActionType.MOVE_ROBBER
            and action.value[1] is not None
            and record.result is not None
            and COLORS[0] not in (action.color, action.value[1])
        )
        if unseen:
            break
        assert counter.certainty() == 1.0
    else:
        pytest.skip("no unseen steal in this game")


def test_rebuilding_from_the_log_matches_following_along():
    game = Game([RandomPlayer(c) for c in COLORS], seed=5)
    following = CardCounter(COLORS[1])
    for _ in range(800):
        if game.winning_color() is not None:
            break
        game.play_tick()
        following.update(game)
    rebuilt = CardCounter(COLORS[1]).update(game)
    assert rebuilt.worlds == pytest.approx(following.worlds)


def test_perceived_game_hides_only_what_it_should():
    game = Game([RandomPlayer(c) for c in COLORS], seed=11)
    counter = CardCounter(COLORS[0])
    for _ in range(1500):
        if game.winning_color() is not None:
            break
        game.play_tick()
    seen = perceived_game(game, counter)
    truth = true_hands(game)
    own = game.state.color_to_index[COLORS[0]]
    assert true_hands(seen)[own] == truth[own]
    assert [sum(h) for h in true_hands(seen)] == [sum(h) for h in truth]
    assert seen.state.resource_freqdeck == game.state.resource_freqdeck
    # Totals of each resource across the table still match the bank.
    for r in range(5):
        assert sum(h[r] for h in true_hands(seen)) == sum(h[r] for h in truth)
    assert true_hands(game) == truth  # the real game is untouched
