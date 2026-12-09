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


DEV = ("KNIGHT", "YEAR_OF_PLENTY", "MONOPOLY", "ROAD_BUILDING", "VICTORY_POINT")


def dev_view(game, color):
    ps = game.state.player_state
    return {
        seat: {card: ps[f"P{seat}_{card}_IN_HAND"] for card in DEV}
        for seat in range(len(game.state.colors))
        if game.state.colors[seat] != color
    }


def game_with_dev_cards(seed=2):
    game = Game([RandomPlayer(c) for c in COLORS], seed=seed)
    for _ in range(150):
        game.play_tick()
    # Deal each opponent cards off the top of the (real) deck, as if bought,
    # including a Victory Point card somewhere.
    state = game.state
    deck = state.development_listdeck
    deck.remove("VICTORY_POINT")
    deck.append("VICTORY_POINT")
    for i, color in enumerate(state.colors):
        if color == COLORS[0]:
            continue
        for _ in range(2):
            card = deck.pop()
            state.player_state[f"P{i}_{card}_IN_HAND"] += 1
            if card == "VICTORY_POINT":
                state.player_state[f"P{i}_ACTUAL_VICTORY_POINTS"] += 1
    return game


def test_dev_cards_are_dealt_from_what_the_seat_has_not_seen():
    game = game_with_dev_cards()
    seen = perceived_game(game, CardCounter(COLORS[0]))
    ps, real = seen.state.player_state, game.state.player_state
    own = game.state.color_to_index[COLORS[0]]
    for seat in range(4):
        # How many each holds, and everything played, stay as they are.
        assert sum(ps[f"P{seat}_{c}_IN_HAND"] for c in DEV) == sum(
            real[f"P{seat}_{c}_IN_HAND"] for c in DEV
        )
        for card in DEV:
            assert ps[f"P{seat}_PLAYED_{card}"] == real[f"P{seat}_PLAYED_{card}"]
        assert ps[f"P{seat}_VICTORY_POINTS"] == real[f"P{seat}_VICTORY_POINTS"]
        assert (
            ps[f"P{seat}_ACTUAL_VICTORY_POINTS"]
            == ps[f"P{seat}_VICTORY_POINTS"] + ps[f"P{seat}_VICTORY_POINT_IN_HAND"]
        )
        assert ps[f"P{seat}_ACTUAL_VICTORY_POINTS"] < seen.vps_to_win or seat == own
    for card in DEV:
        assert ps[f"P{own}_{card}_IN_HAND"] == real[f"P{own}_{card}_IN_HAND"]
    assert len(seen.state.development_listdeck) == len(game.state.development_listdeck)
    assert check_dev_totals(seen)


def check_dev_totals(game):
    from collections import Counter

    from catanatron.models.decks import starting_devcard_bank

    ps = game.state.player_state
    deck = Counter(game.state.development_listdeck)
    for card, count in Counter(starting_devcard_bank()).items():
        total = deck[card] + sum(
            ps[f"P{i}_{card}_IN_HAND"] + ps[f"P{i}_PLAYED_{card}"] for i in range(4)
        )
        if total != count:
            return False
    return True


def test_hidden_dev_cards_do_not_leak():
    game = game_with_dev_cards()
    ps = game.state.player_state
    # Swap one opponent's hidden card with a different one from the deck:
    # same public picture, different truth.
    seat = next(
        i
        for i, c in enumerate(game.state.colors)
        if c != COLORS[0] and any(ps[f"P{i}_{d}_IN_HAND"] for d in DEV)
    )
    held = next(d for d in DEV if ps[f"P{seat}_{d}_IN_HAND"])
    deck = game.state.development_listdeck
    swap = next(i for i, d in enumerate(deck) if d != held)
    other = game.copy()
    ops = other.state.player_state
    new = other.state.development_listdeck[swap]
    other.state.development_listdeck[swap] = held
    ops[f"P{seat}_{held}_IN_HAND"] -= 1
    ops[f"P{seat}_{new}_IN_HAND"] += 1

    a = perceived_game(game, CardCounter(COLORS[0]))
    b = perceived_game(other, CardCounter(COLORS[0]))
    assert dev_view(a, COLORS[0]) == dev_view(b, COLORS[0])
    assert a.state.development_listdeck == b.state.development_listdeck
