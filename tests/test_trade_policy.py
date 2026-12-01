"""Player-to-player trades: offer validation, who gets asked, and how bots answer."""

from unittest.mock import patch

from catanatron.game import Game
from catanatron.models.actions import generate_playable_actions
from catanatron.models.enums import (
    BRICK,
    ORE,
    SHEEP,
    WHEAT,
    WOOD,
    Action,
    ActionPrompt,
    ActionType,
    RESOURCES,
)
from catanatron.models.player import Color, SimplePlayer
from catanatron.players.minimax import AlphaBetaPlayer
from catanatron.players.value import ValueFunctionPlayer
from catanatron.state_functions import (
    get_player_freqdeck,
    player_deck_replenish,
    player_key,
)


def freqdeck(**counts):
    return [counts.get(r.lower(), 0) for r in RESOURCES]


def clear_hand(state, color):
    key = player_key(state, color)
    for r in RESOURCES:
        state.player_state[f"{key}_{r}_IN_HAND"] = 0


def give(state, color, **counts):
    for resource, n in counts.items():
        player_deck_replenish(state, color, resource.upper(), n)


def refresh(game):
    """Hands were edited directly: recompute what is legal."""
    game.playable_actions = generate_playable_actions(game.state)


def game_ready_to_trade(players, offerer_index=0):
    """A game past the initial build phase, where seat `offerer_index` has rolled."""
    game = Game(players, seed=1)
    # Seating is shuffled, so `offerer_index` is a seat, not an index into players.
    color = game.state.colors[offerer_index]
    roll = Action(color, ActionType.ROLL, None)
    with patch("catanatron.apply_action.roll_dice", return_value=(1, 2)):
        while roll not in game.playable_actions:
            game.play_tick()
        game.execute(roll)
    for p in players:
        clear_hand(game.state, p.color)
    return game


def offer(color, gives, gets):
    return Action(color, ActionType.OFFER_TRADE, tuple(gives + gets))


def test_cannot_offer_cards_you_do_not_have():
    players = [SimplePlayer(Color.RED), SimplePlayer(Color.BLUE)]
    game = Game(players, seed=1)
    game = game_ready_to_trade(players, offerer_index=game.state.colors.index(Color.RED))
    action = offer(Color.RED, freqdeck(wood=1), freqdeck(ore=1))

    try:
        game.execute(action)
        raised = False
    except ValueError:
        raised = True
    assert raised

    give(game.state, Color.RED, wood=1)
    game.execute(action)
    assert game.state.current_prompt == ActionPrompt.DECIDE_TRADE


def test_offering_player_is_never_asked_to_answer_own_offer():
    # The offerer sits in the middle of the table (third of four seats).
    players = [SimplePlayer(c) for c in (Color.RED, Color.BLUE, Color.ORANGE, Color.WHITE)]
    game = game_ready_to_trade(players, offerer_index=2)
    seats = game.state.colors
    offerer = seats[2]
    give(game.state, offerer, wood=1)
    game.execute(offer(offerer, freqdeck(wood=1), freqdeck(ore=1)))

    asked = []
    while game.state.current_prompt == ActionPrompt.DECIDE_TRADE:
        color = game.state.current_color()
        asked.append(color)
        game.execute(Action(color, ActionType.REJECT_TRADE, game.state.current_trade))

    assert asked == [seats[0], seats[1], seats[3]]
    assert game.state.current_prompt == ActionPrompt.PLAY_TURN
    assert game.state.current_color() == offerer


def bot_answer(bot_cls, bot_hand, gives, gets, offerer_vps=None):
    human = SimplePlayer(Color.RED)
    bot = bot_cls(Color.BLUE)
    game = Game([human, bot], seed=1)
    game = game_ready_to_trade([human, bot], offerer_index=game.state.colors.index(Color.RED))
    give(game.state, Color.RED, **{k: v for k, v in gives.items()})
    give(game.state, Color.BLUE, **bot_hand)
    if offerer_vps is not None:
        game.state.player_state[f"{player_key(game.state, Color.RED)}_VICTORY_POINTS"] = (
            offerer_vps
        )
    game.execute(offer(Color.RED, freqdeck(**gives), freqdeck(**gets)))
    assert game.state.current_color() == Color.BLUE
    return bot.decide(game, game.playable_actions).action_type


def test_bots_accept_trades_that_complete_their_builds():
    # BLUE is one brick short of a settlement and has spare ore.
    hand = dict(wood=1, sheep=1, wheat=1, ore=3)
    for bot_cls in (AlphaBetaPlayer, ValueFunctionPlayer):
        assert (
            bot_answer(bot_cls, hand, gives=dict(brick=1), gets=dict(ore=1))
            == ActionType.ACCEPT_TRADE
        ), bot_cls


def test_bots_reject_trades_that_break_their_builds():
    # BLUE holds a settlement's worth; giving up its only wheat for ore hurts.
    hand = dict(wood=1, brick=1, sheep=1, wheat=1)
    for bot_cls in (AlphaBetaPlayer, ValueFunctionPlayer):
        assert (
            bot_answer(bot_cls, hand, gives=dict(ore=1), gets=dict(wheat=1))
            == ActionType.REJECT_TRADE
        ), bot_cls


def test_bots_are_stingier_with_a_player_about_to_win():
    hand = dict(wood=1, sheep=1, wheat=1, ore=3)
    assert (
        bot_answer(AlphaBetaPlayer, hand, gives=dict(brick=1), gets=dict(ore=1), offerer_vps=3)
        == ActionType.ACCEPT_TRADE
    )
    # A 2-for-1 that only adds a card is fine normally, not when RED is at 9 of 10.
    hand = dict(wood=1, brick=1, sheep=1)
    assert (
        bot_answer(AlphaBetaPlayer, hand, gives=dict(ore=2), gets=dict(wood=1), offerer_vps=3)
        == ActionType.ACCEPT_TRADE
    )
    assert (
        bot_answer(AlphaBetaPlayer, hand, gives=dict(ore=2), gets=dict(wood=1), offerer_vps=9)
        == ActionType.REJECT_TRADE
    )


def test_trade_moves_cards_when_confirmed():
    players = [SimplePlayer(Color.RED), AlphaBetaPlayer(Color.BLUE)]
    game = Game(players, seed=1)
    game = game_ready_to_trade(players, offerer_index=game.state.colors.index(Color.RED))
    give(game.state, Color.RED, brick=1)
    give(game.state, Color.BLUE, wood=1, sheep=1, wheat=1, ore=3)
    game.execute(offer(Color.RED, freqdeck(brick=1), freqdeck(ore=1)))
    game.play_tick()  # BLUE answers
    assert game.state.current_prompt == ActionPrompt.DECIDE_ACCEPTEES
    confirm = next(
        a for a in game.playable_actions if a.action_type == ActionType.CONFIRM_TRADE
    )
    game.execute(confirm)
    assert get_player_freqdeck(game.state, Color.RED) == freqdeck(ore=1)
    assert get_player_freqdeck(game.state, Color.BLUE) == freqdeck(
        wood=1, brick=1, sheep=1, wheat=1, ore=2
    )
    assert game.state.current_prompt == ActionPrompt.PLAY_TURN


def test_bot_offers_a_trade_that_completes_a_settlement():
    bot = AlphaBetaPlayer(Color.BLUE)
    other = SimplePlayer(Color.RED)
    game = Game([bot, other], seed=1)
    game = game_ready_to_trade([bot, other], offerer_index=game.state.colors.index(Color.BLUE))
    give(game.state, Color.BLUE, wood=1, sheep=2, wheat=1)  # spare sheep, no brick
    give(game.state, Color.RED, brick=2)
    refresh(game)

    action = bot.decide(game, game.playable_actions)
    assert action.action_type == ActionType.OFFER_TRADE
    offered, asked = action.value[:5], action.value[5:]
    assert asked == tuple(freqdeck(brick=1))
    assert offered[RESOURCES.index(BRICK)] == 0 and sum(offered) >= 1

    # The offer goes out, RED accepts, and BLUE confirms with RED.
    game.execute(action)
    game.execute(Action(Color.RED, ActionType.ACCEPT_TRADE, game.state.current_trade))
    confirm = bot.decide(game, game.playable_actions)
    assert confirm.action_type == ActionType.CONFIRM_TRADE
    assert confirm.value[10] == Color.RED

    # Only one offer per turn.
    game.execute(confirm)
    clear_hand(game.state, Color.BLUE)
    give(game.state, Color.BLUE, wood=1, sheep=2, wheat=1)
    refresh(game)
    action = bot.decide(game, game.playable_actions)
    assert action.action_type != ActionType.OFFER_TRADE


def test_bot_does_not_ask_for_cards_nobody_has():
    bot = AlphaBetaPlayer(Color.BLUE)
    other = SimplePlayer(Color.RED)
    game = Game([bot, other], seed=1)
    game = game_ready_to_trade([bot, other], offerer_index=game.state.colors.index(Color.BLUE))
    give(game.state, Color.BLUE, wood=1, sheep=2, wheat=1)  # missing brick
    give(game.state, Color.RED, wood=2)  # but RED has no brick
    refresh(game)

    action = bot.decide(game, game.playable_actions)
    assert not (
        action.action_type == ActionType.OFFER_TRADE
        and action.value[5 + RESOURCES.index(BRICK)] > 0
    )
