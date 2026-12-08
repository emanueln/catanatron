import os

import pytest
import json
from catanatron import Color, Game, RandomPlayer
from catanatron.serialization import SCHEMA_VERSION
from catanatron.web import create_app
from catanatron.web.models import (
    db,
    StoredAction,
    StoredGame,
    get_game_state,
    upsert_game_state,
)


@pytest.fixture
def app():
    """Create and configure a new app instance for each test."""
    database_url = os.environ.get(
        "CATANATRON_TEST_DATABASE_URL",
        "sqlite:///:memory:",
    )
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": database_url,
            "SECRET_KEY": "test",
        }
    )

    with app.app_context():
        db.create_all()

    yield app

    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    """A test client for the app."""
    return app.test_client()


def test_post_game_endpoint(client):
    """Test creating a new game."""
    response = client.post("/api/games", json={"players": ["R", "R"]})
    assert response.status_code == 200
    data = json.loads(response.data)
    assert "game_id" in data
    # Further check: Ensure the game was actually created in the db
    with client.application.app_context():
        assert db.session.get(StoredGame, data["game_id"]) is not None


def test_post_game_endpoint_accepts_custom_config(client):
    response = client.post(
        "/api/games",
        json={
            "players": ["W", "CATANATRON"],
            "map_template": "MINI",
            "vps_to_win": 15,
            "discard_limit": 12,
            "friendly_robber": True,
        },
    )
    assert response.status_code == 200
    data = json.loads(response.data)

    with client.application.app_context():
        game = get_game_state(data["game_id"])
        assert game.friendly_robber is True

    state_response = client.get(f"/api/games/{data['game_id']}/states/latest")
    assert state_response.status_code == 200
    state_data = json.loads(state_response.data)
    land_tiles = [
        tile for tile in state_data["tiles"] if tile["tile"]["type"] != "WATER"
    ]
    assert len(land_tiles) == 7


def test_post_game_endpoint_rejects_invalid_config(client):
    response = client.post(
        "/api/games",
        json={
            "players": ["R"],
            "map_template": "INVALID",
            "vps_to_win": 25,
            "discard_limit": 2,
        },
    )
    assert response.status_code == 400


def test_get_game_endpoint(client):
    """Test retrieving a specific game state."""
    # First, create a game to retrieve
    post_response = client.post("/api/games", json={"players": ["R", "R"]})
    game_id = json.loads(post_response.data)["game_id"]

    # Retrieve the initial state (state_index 0)
    response = client.get(f"/api/games/{game_id}/states/0")
    assert response.status_code == 200
    data = json.loads(response.data)
    assert "nodes" in data
    assert "edges" in data
    assert data["is_initial_build_phase"] is True
    assert data["winning_color"] is None


def test_get_latest_game_endpoint(client):
    """Test retrieving the latest game state."""
    post_response = client.post("/api/games", json={"players": ["R", "R"]})
    game_id = json.loads(post_response.data)["game_id"]

    response = client.get(f"/api/games/{game_id}/states/latest")
    assert response.status_code == 200
    data = json.loads(response.data)
    assert "nodes" in data
    assert "edges" in data
    assert data["is_initial_build_phase"] is True
    assert data["winning_color"] is None


def test_get_game_not_found(client):
    """Test retrieving a non-existent game."""
    response = client.get("/api/games/nonexistentgameid/states/0")
    assert response.status_code == 404


def test_an_empty_post_moves_bots_but_never_the_human(client):
    """An empty post advances a bot; on the human's turn it does nothing."""
    game_id = json.loads(client.post("/api/games", json={"players": ["R", "HUMAN"]}).data)[
        "game_id"
    ]
    state = json.loads(client.get(f"/api/games/{game_id}/states/latest").data)
    human = next(s["color"] for s in state["seats"] if not s["is_bot"])
    bot_moved = False
    while state["current_color"] != human:
        after = json.loads(client.post(f"/api/games/{game_id}/actions", json={}).data)
        assert len(after["action_records"]) > len(state["action_records"])
        state, bot_moved = after, True
    if not bot_moved:  # The human sits first: give the bot a turn to check.
        pick = state["current_playable_actions"][0]
        client.post(f"/api/games/{game_id}/actions", json=pick)
        state = json.loads(client.get(f"/api/games/{game_id}/states/latest").data)
        while state["current_color"] != human:
            after = json.loads(client.post(f"/api/games/{game_id}/actions", json={}).data)
            assert len(after["action_records"]) > len(state["action_records"])
            state = after

    again = json.loads(client.post(f"/api/games/{game_id}/actions", json={}).data)
    assert again["state_index"] == state["state_index"]
    assert again["current_color"] == human


def test_racing_bot_advances_answer_with_the_stored_game(client, monkeypatch):
    """Two "advance" posts that loaded the same state: the one that saves
    second hits the unique (game, index) key and gets the stored game back
    instead of a 500."""
    from sqlalchemy.exc import IntegrityError

    from catanatron.web import api

    game_id = json.loads(client.post("/api/games", json={"players": ["R", "R"]}).data)[
        "game_id"
    ]
    before = json.loads(client.get(f"/api/games/{game_id}/states/latest").data)

    def lost_the_race(game):
        raise IntegrityError("INSERT INTO game_actions", {}, Exception("UNIQUE"))

    monkeypatch.setattr(api, "upsert_game_state", lost_the_race)
    response = client.post(f"/api/games/{game_id}/actions", json={})
    assert response.status_code == 200
    assert json.loads(response.data)["state_index"] == before["state_index"]


def test_repeated_bot_actions_advance_latest_state(client):
    """Latest state should keep advancing across persisted bot turns."""
    post_response = client.post("/api/games", json={"players": ["R", "R"]})
    assert post_response.status_code == 200
    game_id = json.loads(post_response.data)["game_id"]

    latest_before = json.loads(client.get(f"/api/games/{game_id}/states/latest").data)
    first_tick = json.loads(client.post(f"/api/games/{game_id}/actions", json={}).data)
    second_tick = json.loads(client.post(f"/api/games/{game_id}/actions", json={}).data)
    latest_after = json.loads(client.get(f"/api/games/{game_id}/states/latest").data)

    assert first_tick["state_index"] == latest_before["state_index"] + 1
    assert second_tick["state_index"] == first_tick["state_index"] + 1
    assert len(second_tick["action_records"]) == len(first_tick["action_records"]) + 1
    assert latest_after["state_index"] == second_tick["state_index"]
    assert latest_after["action_records"] == second_tick["action_records"]


def test_database_roundtrips_preserve_rng_state_and_continuation(client):
    """Persisted games must resume the same random stream after every load.

    The stream used to survive because the Game was pickled. It now survives
    because it is in the document, so this reloads from the database on every
    tick and checks the game never diverges from one that was never saved.
    """

    def make_players():
        return [RandomPlayer(Color.RED), RandomPlayer(Color.BLUE)]

    persisted_game = Game(make_players(), seed=123)
    uninterrupted_game = Game(make_players(), seed=123)

    with client.application.app_context():
        upsert_game_state(persisted_game)

        for _ in range(25):
            restored_game = get_game_state(persisted_game.id)

            assert restored_game.random is restored_game.state.random
            assert (
                restored_game.state.random.getstate()
                == uninterrupted_game.state.random.getstate()
            )

            restored_game.play_tick()
            uninterrupted_game.play_tick()
            upsert_game_state(restored_game)

    assert [str(r.action) for r in restored_game.state.action_records] == [
        str(r.action) for r in uninterrupted_game.state.action_records
    ]


def test_mcts_analysis_endpoint(client):
    """Test the MCTS analysis endpoint."""
    post_response = client.post("/api/games", json={"players": ["R", "R"]})
    game_id = json.loads(post_response.data)["game_id"]

    # Request MCTS analysis for the latest state
    response = client.get(f"/api/games/{game_id}/states/latest/mcts-analysis")
    assert response.status_code == 200
    data = json.loads(response.data)
    assert data["success"] is True
    assert "probabilities" in data
    # Further checks on probabilities structure if known
    assert len(data["probabilities"]) == 2  # For two players


def test_mcts_analysis_game_not_found(client):
    """Test MCTS analysis for a non-existent game."""
    response = client.get("/api/games/nonexistent/states/nonexistent/mcts-analysis")
    assert response.status_code == 400


# Stress test endpoint is simple, just check if it runs
def test_stress_test_endpoint(client):
    response = client.get("/api/stress-test")
    assert response.status_code == 200
    data = json.loads(response.data)
    assert data["winning_color"] is None


# ===== registry-backed players =====
def test_get_players_endpoint_lists_seatable_players(client):
    response = client.get("/api/players")
    assert response.status_code == 200
    payload = json.loads(response.data)

    by_key = {entry["key"]: entry for entry in payload}
    assert {"CATANATRON", "HUMAN", "R", "W", "AB"} <= set(by_key)
    assert by_key["HUMAN"]["is_bot"] is False
    assert by_key["CATANATRON"]["is_bot"] is True
    # friendly labels, not internal class names
    assert by_key["HUMAN"]["name"] == "Human"
    assert by_key["R"]["name"] == "Random"


def test_get_players_endpoint_has_no_duplicate_aliases(client):
    """Two keys for the same class would show twice in the UI dropdown."""
    payload = json.loads(client.get("/api/players").data)
    names = [entry["name"] for entry in payload]
    assert len(names) == len(set(names))


def test_get_players_endpoint_publishes_param_schema(client):
    payload = json.loads(client.get("/api/players").data)
    alphabeta = next(entry for entry in payload if entry["key"] == "AB")
    depth = next(param for param in alphabeta["params"] if param["name"] == "depth")
    assert depth["type"] == "int"
    assert depth["default"] == 2


def test_post_game_accepts_params_in_a_player_spec(client):
    response = client.post(
        "/api/games", json={"players": ["R", "AB:depth=1:prunning=true"]}
    )
    assert response.status_code == 200
    game_id = json.loads(response.data)["game_id"]

    with client.application.app_context():
        game = get_game_state(game_id)
        bot = next(
            p for p in game.state.players if type(p).__name__ == "AlphaBetaPlayer"
        )
        assert bot.params.depth == 1
        assert bot.params.prunning is True


def test_post_game_accepts_structured_player_specs(client):
    response = client.post(
        "/api/games",
        json={"players": ["R", {"key": "AB", "params": {"depth": 1}}]},
    )
    assert response.status_code == 200
    game_id = json.loads(response.data)["game_id"]
    with client.application.app_context():
        game = get_game_state(game_id)
        bot = next(
            p for p in game.state.players if type(p).__name__ == "AlphaBetaPlayer"
        )
        assert bot.params.depth == 1


def test_post_game_rejects_unknown_player_with_400(client):
    response = client.post("/api/games", json={"players": ["R", "NOSUCHBOT"]})
    assert response.status_code == 400


def test_post_game_rejects_unknown_param_with_400(client):
    response = client.post("/api/games", json={"players": ["R", "AB:dpeth=3"]})
    assert response.status_code == 400


# ===== spectator and seat views =====
def _play_a_while(client, game_id, ticks=30):
    for _ in range(ticks):
        client.post(f"/api/games/{game_id}/actions", json={})
    return json.loads(client.get(f"/api/games/{game_id}/states/latest").data)


def test_the_browser_sees_every_hand_by_default(client):
    """The spectator's view: this is a local app, and watching bots play is
    the point."""
    game_id = json.loads(client.post("/api/games", json={"players": ["R", "R"]}).data)[
        "game_id"
    ]
    data = _play_a_while(client, game_id)
    assert "P0_WOOD_IN_HAND" in data["player_state"]
    assert "P1_WOOD_IN_HAND" in data["player_state"]


def test_asking_for_a_seat_hides_the_other_hands(client):
    game_id = json.loads(client.post("/api/games", json={"players": ["R", "R"]}).data)[
        "game_id"
    ]
    _play_a_while(client, game_id)
    data = json.loads(client.get(f"/api/games/{game_id}/states/latest?as=RED").data)

    mine = data["colors"].index("RED")
    theirs = (mine + 1) % len(data["colors"])
    assert f"P{mine}_WOOD_IN_HAND" in data["player_state"]
    assert f"P{theirs}_WOOD_IN_HAND" not in data["player_state"]
    assert f"P{theirs}_NUM_RESOURCES_IN_HAND" in data["player_state"]


def test_as_human_shows_only_the_human_players_hand(client):
    game_id = json.loads(
        client.post("/api/games", json={"players": ["R", "HUMAN"]}).data
    )["game_id"]
    data = json.loads(client.get(f"/api/games/{game_id}/states/latest?as=HUMAN").data)
    human = next(s["color"] for s in data["seats"] if not s["is_bot"])
    mine = data["colors"].index(human)
    bot = (mine + 1) % len(data["colors"])
    state = data["player_state"]
    assert f"P{mine}_WOOD_IN_HAND" in state
    assert f"P{mine}_KNIGHT_IN_HAND" in state
    # The bot's hand, development cards included, shows only as counts.
    for hidden in ("WOOD_IN_HAND", "KNIGHT_IN_HAND", "VICTORY_POINT_IN_HAND", "ACTUAL_VICTORY_POINTS"):
        assert f"P{bot}_{hidden}" not in state
    assert f"P{bot}_NUM_RESOURCES_IN_HAND" in state
    assert f"P{bot}_NUM_DEVELOPMENT_CARDS_IN_HAND" in state


def test_as_human_watches_as_a_spectator_when_no_one_is_human(client):
    game_id = json.loads(client.post("/api/games", json={"players": ["R", "R"]}).data)[
        "game_id"
    ]
    data = json.loads(client.get(f"/api/games/{game_id}/states/latest?as=HUMAN").data)
    assert "P0_WOOD_IN_HAND" in data["player_state"]
    assert "P1_WOOD_IN_HAND" in data["player_state"]


def test_asking_for_a_seat_that_is_not_playing_is_a_400(client):
    game_id = json.loads(client.post("/api/games", json={"players": ["R", "R"]}).data)[
        "game_id"
    ]
    response = client.get(f"/api/games/{game_id}/states/latest?as=ORANGE")
    assert response.status_code == 400


# ===== persistence: one document, plus what happened =====
def test_game_row_is_json_only(client):
    """The stored game must be plain JSON, with players kept as specs."""
    response = client.post("/api/games", json={"players": ["R", "CATANATRON"]})
    game_id = json.loads(response.data)["game_id"]

    with client.application.app_context():
        row = db.session.get(StoredGame, game_id)
        assert not hasattr(row, "pickle_data")
        document = json.loads(row.base_state)
        assert document["schema_version"] == SCHEMA_VERSION

        # Seating order is shuffled by State.__init__, so compare by key.
        specs = json.loads(row.player_specs)
        by_key = {spec["key"]: spec["params"] for spec in specs}
        assert set(by_key) == {"R", "CATANATRON"}
        assert by_key["R"] == {}
        assert by_key["CATANATRON"] == {
            "depth": 2,
            "prunning": True,
            "value_fn": "base",
            "epsilon": None,
        }


def test_player_specs_stay_aligned_with_seating_order(client):
    """Specs are stored in seating order, which State.__init__ shuffles."""
    response = client.post("/api/games", json={"players": ["R", "CATANATRON"]})
    game_id = json.loads(response.data)["game_id"]

    with client.application.app_context():
        row = db.session.get(StoredGame, game_id)
        specs = json.loads(row.player_specs)
        colors = json.loads(row.base_state)["colors"]

        game = get_game_state(game_id)
        expected = {
            "R": "RandomPlayer",
            "CATANATRON": "Catanatron",
        }
        for spec, color, player in zip(specs, colors, game.state.players):
            assert player.color.value == color
            assert type(player).__name__ == expected[spec["key"]]


def test_game_survives_a_full_database_round_trip(client):
    """Play some ticks, reload from the database, keep playing."""
    response = client.post("/api/games", json={"players": ["R", "R"]})
    game_id = json.loads(response.data)["game_id"]

    for _ in range(12):
        assert client.post(f"/api/games/{game_id}/actions").status_code == 200

    with client.application.app_context():
        game = get_game_state(game_id)
        assert len(game.state.action_records) == 12
        assert game.playable_actions

    assert client.post(f"/api/games/{game_id}/actions").status_code == 200
    with client.application.app_context():
        assert len(get_game_state(game_id).state.action_records) == 13


def test_one_row_per_game_and_one_small_row_per_action(client):
    """The whole point: a game is a document plus a log, not a document per
    tick."""
    game_id = json.loads(client.post("/api/games", json={"players": ["R", "R"]}).data)[
        "game_id"
    ]
    for _ in range(40):
        client.post(f"/api/games/{game_id}/actions", json={})

    with client.application.app_context():
        games = db.session.query(StoredGame).filter_by(uuid=game_id).all()
        actions = db.session.query(StoredAction).filter_by(uuid=game_id).all()
        assert len(games) == 1, "one row, however long the game runs"
        assert len(actions) == games[0].head_index == 40

        documents = len(games[0].base_state)
        log = sum(len(a.payload) for a in actions)
        assert log < documents / 4, (
            f"the log should be small next to one document "
            f"(log {log}B vs document {documents}B)"
        )


def test_an_earlier_state_is_replayed_not_stored(client):
    """Historical states are derived, and must match what the game really
    looked like at that point."""
    game_id = json.loads(client.post("/api/games", json={"players": ["R", "R"]}).data)[
        "game_id"
    ]

    seen = []
    for _ in range(20):
        payload = json.loads(client.post(f"/api/games/{game_id}/actions", json={}).data)
        seen.append(payload)

    for snapshot in seen[:-1]:  # every state but the live one
        index = snapshot["state_index"]
        replayed = json.loads(client.get(f"/api/games/{game_id}/states/{index}").data)
        assert replayed["action_records"] == snapshot["action_records"]
        assert replayed["player_state"] == snapshot["player_state"]
        assert replayed["current_color"] == snapshot["current_color"]


def test_saving_the_same_state_twice_adds_nothing(client):
    """The old upsert was an unconditional insert, so re-saving an unchanged
    game duplicated its whole document."""
    game_id = json.loads(client.post("/api/games", json={"players": ["R", "R"]}).data)[
        "game_id"
    ]

    with client.application.app_context():
        game = get_game_state(game_id)
        for _ in range(3):
            upsert_game_state(game)
        assert db.session.query(StoredGame).filter_by(uuid=game_id).count() == 1
        assert db.session.query(StoredAction).filter_by(uuid=game_id).count() == 0


def test_the_latest_state_is_read_not_replayed(client):
    """Nearly every request wants the current state, so it must not cost a
    replay of the whole game."""
    game_id = json.loads(client.post("/api/games", json={"players": ["R", "R"]}).data)[
        "game_id"
    ]
    for _ in range(12):
        client.post(f"/api/games/{game_id}/actions", json={})

    with client.application.app_context():
        live = get_game_state(game_id)
        db.session.query(StoredAction).filter_by(uuid=game_id).delete()
        db.session.commit()

        without_a_log = get_game_state(game_id)
        assert len(without_a_log.state.action_records) == len(live.state.action_records)
        assert without_a_log.state.random.getstate() == live.state.random.getstate()


def test_a_truncated_log_is_an_error_not_a_wrong_state(client):
    """Replaying over a hole would quietly hand back a state the game never
    had."""
    game_id = json.loads(client.post("/api/games", json={"players": ["R", "R"]}).data)[
        "game_id"
    ]
    for _ in range(12):
        client.post(f"/api/games/{game_id}/actions", json={})

    with client.application.app_context():
        db.session.query(StoredAction).filter(
            StoredAction.uuid == game_id, StoredAction.index == 4
        ).delete()
        db.session.commit()

    assert client.get(f"/api/games/{game_id}/states/8").status_code == 500


def test_a_state_the_game_never_reached_is_404(client):
    game_id = json.loads(client.post("/api/games", json={"players": ["R", "R"]}).data)[
        "game_id"
    ]
    client.post(f"/api/games/{game_id}/actions", json={})
    assert client.get(f"/api/games/{game_id}/states/99").status_code == 404


def test_human_seat_is_not_a_bot_after_reload(client):
    response = client.post("/api/games", json={"players": ["HUMAN", "CATANATRON"]})
    game_id = json.loads(response.data)["game_id"]
    with client.application.app_context():
        game = get_game_state(game_id)
        assert [p.is_bot for p in game.state.players].count(False) == 1


def test_delete_game_removes_it_and_its_log(app, client):
    keep = json.loads(client.post("/api/games", json={"players": ["R", "R"]}).data)["game_id"]
    doomed = json.loads(client.post("/api/games", json={"players": ["R", "R"]}).data)["game_id"]
    for game_id in (keep, doomed):
        _play_a_while(client, game_id, ticks=5)

    assert client.delete(f"/api/games/{doomed}").status_code == 204

    listed = [g["game_id"] for g in json.loads(client.get("/api/games").data)]
    assert doomed not in listed and keep in listed
    assert client.get(f"/api/games/{doomed}/states/latest").status_code == 404
    assert client.get(f"/api/games/{doomed}/states/2").status_code == 404
    # The other game, log included, is untouched.
    assert client.get(f"/api/games/{keep}/states/2").status_code == 200

    from catanatron.web.models import GameActivity, StoredAction, db

    with app.app_context():
        for table in (StoredAction, GameActivity):
            assert db.session.query(table).filter_by(uuid=doomed).count() == 0
            assert db.session.query(table).filter_by(uuid=keep).count() > 0


def test_delete_unknown_game_is_a_404(client):
    assert client.delete("/api/games/nope").status_code == 404


def test_stronger_catanatron_is_seatable(client):
    by_key = {e["key"]: e for e in json.loads(client.get("/api/players").data)}
    assert by_key["CATANATRON_PLUS"]["name"] == "Catanatron+"
    assert by_key["CATANATRON_PLUS"]["is_bot"] is True
    response = client.post("/api/games", json={"players": ["HUMAN", "CATANATRON_PLUS"]})
    assert response.status_code == 200


def test_terminal_human_is_not_offered_or_seatable(client):
    keys = {e["key"] for e in json.loads(client.get("/api/players").data)}
    assert "H" not in keys
    response = client.post("/api/games", json={"players": ["H", "CATANATRON"]})
    assert response.status_code == 400


# ===== trades a human can't take =====
def _offer_to_a_human(human_has_sheep):
    from catanatron.models.enums import Action, ActionPrompt, ActionType
    from catanatron.models.player import SimplePlayer
    from catanatron.web.players import WebHumanPlayer
    from tests.test_trade_policy import freqdeck, game_ready_to_trade, give

    players = [SimplePlayer(Color.RED), WebHumanPlayer(Color.BLUE)]
    game = game_ready_to_trade(players, offerer_index=0)
    offerer, human = game.state.colors
    give(game.state, offerer, wheat=1)
    if human_has_sheep:
        give(game.state, human, sheep=1)
    game.execute(
        Action(offerer, ActionType.OFFER_TRADE, tuple(freqdeck(wheat=1) + freqdeck(sheep=1)))
    )
    assert game.state.current_prompt == ActionPrompt.DECIDE_TRADE
    return game, human


def test_a_trade_the_human_cannot_take_is_refused_for_them():
    from catanatron.models.enums import ActionPrompt, ActionType
    from catanatron.web.api import pass_on_trades_you_cannot_take

    game, human = _offer_to_a_human(human_has_sheep=False)
    assert pass_on_trades_you_cannot_take(game)
    assert game.state.current_prompt != ActionPrompt.DECIDE_TRADE
    last = game.state.action_records[-1].action
    assert (last.color, last.action_type) == (human, ActionType.REJECT_TRADE)


def test_a_trade_the_human_can_take_waits_for_them():
    from catanatron.models.enums import ActionPrompt
    from catanatron.web.api import pass_on_trades_you_cannot_take

    game, _ = _offer_to_a_human(human_has_sheep=True)
    assert not pass_on_trades_you_cannot_take(game)
    assert game.state.current_prompt == ActionPrompt.DECIDE_TRADE


def test_mcts_analysis_missing_game_returns_404_not_500(client):
    response = client.get("/api/games/nonexistent/states/latest/mcts-analysis")
    assert response.status_code == 404


def test_perspective_hides_opponent_playable_actions(client):
    game_id = json.loads(client.post("/api/games", json={"players": ["R", "R"]}).data)[
        "game_id"
    ]
    spectator = json.loads(client.get(f"/api/games/{game_id}/states/latest").data)
    current = spectator["current_color"]
    other = next(c for c in spectator["colors"] if c != current)

    own_view = json.loads(
        client.get(f"/api/games/{game_id}/states/latest?as={current}").data
    )
    other_view = json.loads(
        client.get(f"/api/games/{game_id}/states/latest?as={other}").data
    )
    assert len(own_view["current_playable_actions"]) > 0
    assert other_view["current_playable_actions"] == []
