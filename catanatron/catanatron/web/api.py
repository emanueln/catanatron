import json
import logging
import traceback

from flask import Response, Blueprint, jsonify, abort, request
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException

from catanatron.web.models import (
    db,
    delete_game,
    get_game_state,
    list_games,
    upsert_game_state,
)
from catanatron.serialization import action_from_json, web_view
from catanatron.models.player import Color, HumanPlayer
from catanatron.game import Game
from catanatron.models.enums import ActionPrompt, ActionType
from catanatron.models.map import build_map
from catanatron.players.minimax import AlphaBetaPlayer
from catanatron.registry import REGISTRY, describe, SpecError
from catanatron.web.players import register_web_players
from catanatron.web.mcts_analysis import GameAnalyzer

bp = Blueprint("api", __name__, url_prefix="/api")
VALID_MAP_TEMPLATES = {"BASE", "MINI", "TOURNAMENT"}

register_web_players()


@bp.route("/players", methods=("GET",))
def get_players_endpoint():
    """List the players this server can seat, and the params each accepts."""
    return jsonify(
        [
            describe(key, REGISTRY[key])
            for key in sorted(REGISTRY)
            if _web_seatable(REGISTRY[key])
        ]
    )


def _web_seatable(player_class) -> bool:
    """The terminal human reads moves from the server's stdin: a game with
    one in it would wait forever."""
    return not issubclass(player_class, HumanPlayer)


@bp.route("/games", methods=("POST",))
def post_game_endpoint():
    if not request.is_json or request.json is None or "players" not in request.json:
        abort(400, description="Missing or invalid JSON body: 'players' key required")

    player_keys = request.json["players"]
    if not isinstance(player_keys, list) or not 2 <= len(player_keys) <= 4:
        abort(400, description="'players' must be a list with 2 to 4 entries")

    map_template = request.json.get("map_template", "BASE")
    if map_template not in VALID_MAP_TEMPLATES:
        abort(
            400,
            description="'map_template' must be one of BASE, MINI, or TOURNAMENT",
        )

    discard_limit = request.json.get("discard_limit", 7)
    if (
        isinstance(discard_limit, bool)
        or not isinstance(discard_limit, int)
        or not 5 <= discard_limit <= 20
    ):
        abort(400, description="'discard_limit' must be an integer between 5 and 20")

    vps_to_win = request.json.get("vps_to_win", 10)
    if (
        isinstance(vps_to_win, bool)
        or not isinstance(vps_to_win, int)
        or not 3 <= vps_to_win <= 20
    ):
        abort(400, description="'vps_to_win' must be an integer between 3 and 20")

    friendly_robber = request.json.get("friendly_robber", False)
    if not isinstance(friendly_robber, bool):
        abort(400, description="'friendly_robber' must be a boolean")

    starting_cards_from_both = request.json.get("starting_cards_from_both", False)
    if not isinstance(starting_cards_from_both, bool):
        abort(400, description="'starting_cards_from_both' must be a boolean")

    try:
        players = REGISTRY.build_all(player_keys)
    except SpecError as error:
        abort(400, description=str(error))
    if not all(_web_seatable(type(p)) for p in players):
        abort(400, description="the terminal human player cannot be seated from the web")
    catan_map = build_map(map_template)

    game = Game(
        players=players,
        discard_limit=discard_limit,
        friendly_robber=friendly_robber,
        starting_cards_from_both=starting_cards_from_both,
        vps_to_win=vps_to_win,
        catan_map=catan_map,
    )
    upsert_game_state(game)
    return jsonify({"game_id": game.id})


def _seats(player_specs, colors):
    """Who sits where: color, registry key, display name, and whether a bot."""
    seats = []
    for spec, color in zip(player_specs, colors):
        key = spec["key"]
        cls = REGISTRY[key] if key in REGISTRY else None
        name = describe(key, cls)["name"] if cls else key
        is_bot = getattr(cls, "IS_BOT", True) if cls else True
        seats.append({"color": color, "key": key, "name": name, "is_bot": is_bot})
    return seats


def _view(game, perspective=None):
    """web_view plus who is seated where, for the game screen."""
    view = web_view(game, perspective)
    specs = [REGISTRY.spec_of(p) for p in game.state.players]
    view["seats"] = _seats(specs, [p.color.value for p in game.state.players])
    return view


@bp.route("/games", methods=("GET",))
def list_games_endpoint():
    """Saved games, most recently played first, summarized for the home page."""
    games = []
    for stored, activity in list_games():
        doc = json.loads(stored.head_state)
        specs = json.loads(stored.player_specs)
        # Specs are stored in seat order, like the document's colors.
        seats = _seats(specs, doc["colors"])
        ps = doc["player_state"]
        actual_vps = {
            color: ps.get(f"P{i}_ACTUAL_VICTORY_POINTS", ps.get(f"P{i}_VICTORY_POINTS", 0))
            for i, color in enumerate(doc["colors"])
        }
        vps_to_win = doc["game"]["vps_to_win"]
        turn_index = doc.get("current_turn_index", 0)
        turn_color = (
            doc["colors"][turn_index]
            if 0 <= turn_index < len(doc["colors"])
            else None
        )
        winner = (
            turn_color
            if turn_color is not None and actual_vps.get(turn_color, 0) >= vps_to_win
            else None
        )
        has_human = any(not s["is_bot"] for s in seats)
        if winner is None and has_human:
            # Don't leak bots' hidden VP development cards on active games.
            vps = {
                seat["color"]: (
                    actual_vps[seat["color"]]
                    if not seat["is_bot"]
                    else ps.get(f"P{i}_VICTORY_POINTS", 0)
                )
                for i, seat in enumerate(seats)
            }
        else:
            vps = actual_vps
        games.append(
            {
                "game_id": stored.uuid,
                "seats": seats,
                "victory_points": vps,
                "vps_to_win": vps_to_win,
                "num_turns": doc.get("num_turns", 0),
                "state_index": stored.head_index,
                "winning_color": winner,
                "created_at": activity.created_at.isoformat() if activity else None,
                "updated_at": activity.updated_at.isoformat() if activity else None,
            }
        )
    return jsonify(games)


@bp.route("/games/<string:game_id>", methods=("DELETE",))
def delete_game_endpoint(game_id):
    if not delete_game(game_id):
        abort(404, description="Resource not found")
    return Response(status=204)


@bp.route("/games/<string:game_id>/states/<string:state_index>", methods=("GET",))
def get_game_endpoint(game_id, state_index):
    parsed_state_index = _parse_state_index(state_index)
    game = get_game_state(game_id, parsed_state_index)
    if game is None:
        abort(404, description="Resource not found")

    payload = json.dumps(_view(game, _perspective(game)))
    return Response(
        response=payload,
        status=200,
        mimetype="application/json",
    )


def pass_on_trades_you_cannot_take(game):
    """Refuse, for a human, an offer they don't hold the cards to accept.

    Their only choice is to say no, so waiting on the browser for it just
    stalls the table. Returns whether anything was played.
    """
    played = False
    while (
        game.winning_color() is None
        and game.state.current_prompt == ActionPrompt.DECIDE_TRADE
        and not game.state.current_player().is_bot
    ):
        options = {a.action_type for a in game.playable_actions}
        if options != {ActionType.REJECT_TRADE}:
            break
        game.execute(game.playable_actions[0])
        played = True
    return played


@bp.route("/games/<string:game_id>/actions", methods=["POST"])
def post_action_endpoint(game_id):
    game = get_game_state(game_id)
    if game is None:
        abort(404, description="Resource not found")

    if game.winning_color() is not None:
        return Response(
            response=json.dumps(_view(game, _perspective(game))),
            status=200,
            mimetype="application/json",
        )

    payload = request.get_json(silent=True)
    body_is_empty = (not request.data) or payload is None or payload == {}
    try:
        changed = False
        if game.state.current_player().is_bot:
            game.play_tick()
            changed = True
        elif body_is_empty:
            # "Advance the bots" arrived on a human's turn: two such requests
            # can race (a second tab, a doubled effect), and the second must
            # not move the human's seat for them. Only the human plays it.
            pass
        else:
            try:
                action = action_from_json(payload)
                game.execute(action)
            except (ValueError, KeyError, IndexError, TypeError) as error:
                abort(400, description=f"Invalid action: {error}")
            changed = True
        if pass_on_trades_you_cannot_take(game):
            changed = True
        if changed:
            upsert_game_state(game)
    except IntegrityError:
        # A concurrent request saved this move first (both loaded the same
        # state). Its result stands; answer with the game as stored.
        db.session.rollback()
        game = get_game_state(game_id)

    return Response(
        response=json.dumps(_view(game, _perspective(game))),
        status=200,
        mimetype="application/json",
    )


@bp.route("/stress-test", methods=["GET"])
def stress_test_endpoint():
    params = AlphaBetaPlayer.Params(depth=2, prunning=True)
    players = [AlphaBetaPlayer(color, params) for color in Color]
    game = Game(players=players)
    game.play_tick()
    return Response(
        response=json.dumps(_view(game)),
        status=200,
        mimetype="application/json",
    )


@bp.route(
    "/games/<string:game_id>/states/<string:state_index>/mcts-analysis", methods=["GET"]
)
def mcts_analysis_endpoint(game_id, state_index):
    """Get MCTS analysis for specific game state."""
    logging.info(f"MCTS analysis request for game {game_id} at state {state_index}")

    # Convert 'latest' to None for consistency with get_game_state
    parsed_state_index = _parse_state_index(state_index)
    try:
        game = get_game_state(game_id, parsed_state_index)
        if game is None:
            logging.error(
                f"Game/state not found: {game_id}/{state_index}"
            )  # Use original state_index for logging
            abort(404, description="Game state not found")

        analyzer = GameAnalyzer(num_simulations=100)
        probabilities = analyzer.analyze_win_probabilities(game)

        logging.info(f"Analysis successful. Probabilities: {probabilities}")
        return Response(
            response=json.dumps(
                {
                    "success": True,
                    "probabilities": probabilities,
                    "state_index": (
                        parsed_state_index
                        if parsed_state_index is not None
                        else len(game.state.action_records)
                    ),
                }
            ),
            status=200,
            mimetype="application/json",
        )

    except HTTPException:
        raise
    except Exception as e:
        logging.error(f"Error in MCTS analysis endpoint: {str(e)}")
        logging.error(traceback.format_exc())
        return Response(
            response=json.dumps({"success": False, "error": str(e)}),
            status=500,
            mimetype="application/json",
        )


def _perspective(game):
    """The seat whose eyes to see the table through, from ``?as=RED``.

    Without it the browser gets the spectator's view, which is every hand
    face up. This is a display mode, not a secret: the client picks it.

    ``?as=HUMAN`` means the human player's seat, so a browser that does not
    know its color yet still sees only its own hand: other players' cards,
    development cards included, show as counts. Once the game is over (or
    when no human is seated) it is the spectator's view, hands revealed.
    """
    color = request.args.get("as")
    if color is None:
        return None
    if color.upper() == "HUMAN":
        if game.winning_color() is not None:
            return None
        humans = [p.color.value for p in game.state.players if not p.is_bot]
        return humans[0] if humans else None
    seated = [c.value for c in game.state.colors]
    if color.upper() not in seated:
        abort(400, description=f"'as' must be one of {', '.join(seated)}")
    return color.upper()


def _parse_state_index(state_index_str: str):
    """Helper function to parse and validate state_index."""
    if state_index_str == "latest":
        return None
    try:
        return int(state_index_str)
    except ValueError:
        abort(
            400,
            description="Invalid state_index format. state_index must be an integer or 'latest'.",
        )


# ===== Debugging Routes
# @app.route(
#     "/games/<string:game_id>/players/<int:player_index>/features", methods=["GET"]
# )
# def get_game_feature_vector(game_id, player_index):
#     game = get_game_state(game_id)
#     if game is None:
#         abort(404, description="Resource not found")

#     return create_sample(game, game.state.colors[player_index])


# @app.route("/games/<string:game_id>/value-function", methods=["GET"])
# def get_game_value_function(game_id):
#     game = get_game_state(game_id)
#     if game is None:
#         abort(404, description="Resource not found")

#     # model = tf.keras.models.load_model("data/models/mcts-rep-a")
#     model2 = tf.keras.models.load_model("data/models/mcts-rep-b")
#     feature_ordering = get_feature_ordering()
#     indices = [feature_ordering.index(f) for f in NUMERIC_FEATURES]
#     data = {}
#     for color in game.state.colors:
#         sample = create_sample_vector(game, color)
#         # scores = model.call(tf.convert_to_tensor([sample]))

#         inputs1 = [create_board_tensor(game, color)]
#         inputs2 = [[float(sample[i]) for i in indices]]
#         scores2 = model2.call(
#             [tf.convert_to_tensor(inputs1), tf.convert_to_tensor(inputs2)]
#         )
#         data[color.value] = float(scores2.numpy()[0][0])

#     return data
