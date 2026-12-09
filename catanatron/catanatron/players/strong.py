"""A stronger Catanatron: same search, a better-informed position score.

The stock value function (players/value.py) has blind spots a human learns
to exploit:

* it only watches one opponent, the next player in turn order, so the bot
  never blocks whoever is actually winning;
* the robber shortcut used by Catanatron always targets the first other
  seat, whatever the scores;
* the 7-card discard risk is a rounding error next to everything else;
* it counts its own points as the table sees them, so a hidden Victory
  Point card is worth no more than any other dev card in hand;
* it ignores ports, how scarce each resource is on this board, and whether
  its numbers are spread out, which good human players all weigh when
  placing settlements.

Each fix is a switch in ``StrongParams`` so the benchmark
(``python -m catanatron.bench``) can measure them one at a time.
"""

import functools
from dataclasses import dataclass, field, replace

from catanatron.features import (
    build_production_features,
    reachability_features,
    resource_hand_features,
)
from catanatron.models.enums import CITY, RESOURCES, SETTLEMENT, ActionType
from catanatron.models.map import number_probability
from catanatron.models.board import STATIC_GRAPH
from catanatron.players.minimax import AlphaBetaPlayer
from catanatron.players.trade_tempo import hand_tempo
from catanatron.players.tree_search_utils import list_prunned_actions
from catanatron.players.value import DEFAULT_WEIGHTS, value_production
from catanatron.state_functions import (
    get_longest_road_length,
    get_played_dev_cards,
    get_player_buildings,
    player_key,
    player_num_dev_cards,
    player_num_resource_cards,
)

_production = build_production_features(True)


@dataclass(frozen=True)
class StrongParams:
    """Defaults are what measured best; the rest were no better than stock
    (see ``variants()`` and the benchmark in catanatron.bench)."""

    #: How opponents' production counts: "next" (stock: the next seat only),
    #: "all" (average over opponents), "leader" (weighted toward whoever has
    #: the most points). Neither alternative beat "next".
    enemies: str = "next"
    #: Weight on the best opponent's public points (stock: ignored).
    enemy_vps: float = 0.0
    #: Robber: "first" (stock: first other seat), "leader" (most points).
    robber: str = "leader"
    #: Penalty for holding more than the discard limit: per card over it
    #: when ``discard_scaled``, else flat (stock: a flat -5).
    discard_per_card: float = -5.0
    discard_scaled: bool = False
    #: Own hidden Victory Point cards, as a fraction of a public point
    #: (stock: 0, they only count as a dev card in hand).
    hidden_vps: float = 0.5
    #: Ports, in production units: a 2:1 port is worth this fraction of
    #: what we produce of its resource, a 3:1 this fraction of everything
    #: we produce (stock: 0).
    port_2to1: float = 0.0
    port_3to1: float = 0.0
    #: Weight each resource's production by how rare it is on this board,
    #: (board average / board total) ** scarcity (stock: 0, all equal).
    scarcity: float = 1.0
    #: Bonus, in production units, per unit of chance that a roll pays us
    #: anything at all: spreading over different numbers (stock: 0).
    number_spread: float = 0.0
    #: Bonus per distinct resource produced, in pips (stock: 4).
    variety: float = 4.0
    #: How soon the hand lets us build (trade_tempo.hand_tempo, roughly in
    #: points), times this fraction of a public point; discounted for the
    #: chance of losing half the hand to a 7 when over the limit (stock: 0,
    #: the hand only counts through tiny card-count and synergy terms).
    tempo: float = 0.2
    #: The best open settlement spot within TARGET_ROADS roads: its
    #: production times this, times target_discount per road still needed
    #: (stock: 0; only spots one road away count, and barely).
    target: float = 0.0
    target_discount: float = 0.6
    #: In the target term, a port spot also adds the port's worth to us, as
    #: in deny_ports (stock: 0).
    target_ports: float = 0.0
    #: Settlements before cities: in the tempo term, while we still have
    #: settlements to place, a settlement is worth this and a city 2 - this
    #: (stock: both 1).
    settlement_worth: float = 1.0
    #: Longest Road race, in fractions of its 2 points: a player without the
    #: title is credited 2 * lr_race * 0.6 ** (roads still needed to take it)
    #: (stock: 0; road length is a rounding error until the title moves).
    lr_race: float = 0.0
    #: Denial: each opponent's best open spot within TARGET_ROADS roads (as
    #: in `target`, weighted toward the points leader) counts against us at
    #: this fraction, so taking or blocking it gains us that much (stock: 0;
    #: where an opponent is heading never counts).
    deny: float = 0.0
    #: In the denial term, a port spot is also worth the trading it gives
    #: that player: k/2 of their production of a 2:1 port's resource, k*0.15
    #: of all their production for a 3:1 (stock: 0).
    deny_ports: float = 0.0
    weights: dict = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))


def _vps(state, color):
    return state.player_state[f"{player_key(state, color)}_VICTORY_POINTS"]


@functools.lru_cache(maxsize=64)
def _scarcity_weights(catan_map, exponent):
    """Resource -> weight; rarer resources on this board weigh more."""
    totals = {r: 0.0 for r in RESOURCES}
    for tile in catan_map.land_tiles.values():
        if tile.resource is not None:
            totals[tile.resource] += number_probability(tile.number)
    average = sum(totals.values()) / len(totals)
    raw = {r: (average / t if t else 1.0) ** exponent for r, t in totals.items()}
    norm = sum(raw.values()) / len(raw)
    return {r: v / norm for r, v in raw.items()}


PIP = 2.778 / 100  # one pip (a 2 or 12) in production units
# value.value_production's order, so sums match it to the last bit.
_ORDER = ("WHEAT", "ORE", "SHEEP", "WOOD", "BRICK")


def _production_value(sample, player, weights=None, variety=0.0):
    """Like value.value_production, with optional per-resource weights."""
    total, kinds = 0, 0
    for r in _ORDER:
        amount = sample[f"EFFECTIVE_{player}_{r}_PRODUCTION"]
        total += amount * (weights[r] if weights else 1.0)
        kinds += amount != 0
    return total + kinds * variety * PIP


def _number_spread(state, color):
    """Chance that a roll pays this color anything (robber aside)."""
    board_map = state.board.map
    robbed = board_map.tiles.get(state.board.robber_coordinate)
    numbers = set()
    for node in get_player_buildings(state, color, SETTLEMENT) + get_player_buildings(
        state, color, CITY
    ):
        for tile in board_map.adjacent_tiles[node]:
            if tile.resource is not None and tile is not robbed:
                numbers.add(tile.number)
    return sum(number_probability(n) for n in numbers)


TARGET_ROADS = 3


@functools.lru_cache(maxsize=64)
def _port_of_node(catan_map):
    """Node -> its port's resource (None for 3:1), for nodes on a port."""
    return {n: r for r, nodes in catan_map.port_nodes.items() for n in nodes}


def _port_bonus(state, color, sample, prefix, k):
    """Port resource (None for 3:1) -> what that port adds to `color`'s spot
    value: k/2 of their production of a 2:1 port's resource, k*0.15 of all
    their production for a 3:1. Ports they already have add nothing."""
    production = {r: sample[f"EFFECTIVE_{prefix}_{r}_PRODUCTION"] for r in RESOURCES}
    bonus = {r: k * 0.5 * production[r] for r in RESOURCES}
    bonus[None] = k * 0.15 * sum(production.values())
    for owned in state.board.get_player_port_resources(color):
        bonus[owned] = 0.0
    return bonus


def _best_target(state, color, scarce, discount, port_bonus=None):
    """Best open settlement spot reachable by building roads, as production
    discounted by the roads still needed (0 roads: buildable now). With
    `port_bonus`, a port spot also adds its entry for that port."""
    board = state.board
    board_map = board.map
    ports = _port_of_node(board_map) if port_bonus else None
    occupied = board.buildings
    starts = {n for comp in board.connected_components[color] for n in comp}
    if not starts:
        return 0.0
    # 0-1 BFS: own roads are free, empty edges cost a road, other players'
    # roads and buildings block.
    dist = {n: 0 for n in starts}
    frontier = list(starts)
    best = 0.0
    while frontier:
        next_frontier = []
        for node in frontier:
            d = dist[node]
            if node in board.board_buildable_ids:
                production = board_map.node_production[node]
                value = sum(
                    p * (scarce[r] if scarce else 1.0) for r, p in production.items()
                )
                if ports is not None and node in ports:
                    value += port_bonus[ports[node]]
                best = max(best, value * discount**d)
            for neighbor in STATIC_GRAPH.neighbors(node):
                if neighbor not in board_map.land_nodes:
                    continue
                owner = board.roads.get((node, neighbor))
                if owner is not None and owner != color:
                    continue
                if neighbor in occupied and occupied[neighbor][0] != color:
                    continue
                nd = d + (0 if owner == color else 1)
                if nd <= TARGET_ROADS and nd < dist.get(neighbor, TARGET_ROADS + 1):
                    dist[neighbor] = nd
                    (frontier if nd == d else next_frontier).append(neighbor)
        frontier = next_frontier
    return best


def _port_value(state, color, sample, p2, p3):
    ports = state.board.get_player_port_resources(color)
    if not ports:
        return 0.0
    value = 0.0
    for resource in ports:
        if resource is not None:
            value += p2 * sample[f"EFFECTIVE_P0_{resource}_PRODUCTION"]
    if None in ports:
        value += p3 * sum(sample[f"EFFECTIVE_P0_{r}_PRODUCTION"] for r in RESOURCES)
    return value


def _enemy_weights(game, color, mode):
    """Opponent i (1..n-1, turn order from `color`) -> weight, summing to 1."""
    colors = game.state.colors
    start = colors.index(color)
    enemies = [colors[(start + i) % len(colors)] for i in range(1, len(colors))]
    if mode == "next":
        return {1: 1.0}
    if mode == "all":
        return {i: 1.0 / len(enemies) for i in range(1, len(colors))}
    # "leader": everyone counts a little, the points leader counts most.
    scores = [_vps(game.state, e) for e in enemies]
    top = max(scores)
    raw = [1.0 + 3.0 * (s == top) + s / 10.0 for s in scores]
    total = sum(raw)
    return {i + 1: r / total for i, r in enumerate(raw)}


def strong_value_fn(params: StrongParams):
    w = params.weights

    def fn(game, p0_color):
        state = game.state
        sample = _production(game, p0_color)
        scarce = (
            _scarcity_weights(state.board.map, params.scarcity)
            if params.scarcity
            else None
        )
        production = _production_value(sample, "P0", scarce, params.variety)
        if params.number_spread:
            production += params.number_spread * _number_spread(state, p0_color)
        if params.port_2to1 or params.port_3to1:
            production += _port_value(
                state, p0_color, sample, params.port_2to1, params.port_3to1
            )
        if params.target:
            bonus = (
                _port_bonus(state, p0_color, sample, "P0", params.target_ports)
                if params.target_ports
                else None
            )
            production += params.target * _best_target(
                state, p0_color, scarce, params.target_discount, bonus
            )
        enemy_production = sum(
            weight * _production_value(sample, f"P{i}", scarce)
            for i, weight in _enemy_weights(game, p0_color, params.enemies).items()
        )
        if params.deny:
            colors = state.colors
            start = colors.index(p0_color)
            for i, weight in _enemy_weights(game, p0_color, "leader").items():
                enemy = colors[(start + i) % len(colors)]
                if not state.player_state[
                    f"{player_key(state, enemy)}_SETTLEMENTS_AVAILABLE"
                ]:
                    continue
                bonus = (
                    _port_bonus(state, enemy, sample, f"P{i}", params.deny_ports)
                    if params.deny_ports
                    else None
                )
                enemy_production += (
                    params.deny
                    * weight
                    * _best_target(state, enemy, scarce, params.target_discount, bonus)
                )

        key = player_key(state, p0_color)
        longest_road_length = get_longest_road_length(state, p0_color)

        reach = reachability_features(game, p0_color, 2)
        reachable_0 = sum(reach[f"P0_0_ROAD_REACHABLE_{r}"] for r in RESOURCES)
        reachable_1 = sum(reach[f"P0_1_ROAD_REACHABLE_{r}"] for r in RESOURCES)

        hand = resource_hand_features(game, p0_color)
        distance_to_city = (
            max(2 - hand["P0_WHEAT_IN_HAND"], 0) + max(3 - hand["P0_ORE_IN_HAND"], 0)
        ) / 5.0
        distance_to_settlement = (
            max(1 - hand["P0_WHEAT_IN_HAND"], 0)
            + max(1 - hand["P0_SHEEP_IN_HAND"], 0)
            + max(1 - hand["P0_BRICK_IN_HAND"], 0)
            + max(1 - hand["P0_WOOD_IN_HAND"], 0)
        ) / 4.0
        hand_synergy = (2 - distance_to_city - distance_to_settlement) / 2

        num_in_hand = player_num_resource_cards(state, p0_color)
        over = num_in_hand - state.discard_limit
        if over <= 0:
            discard_penalty = 0
        elif params.discard_scaled:
            discard_penalty = params.discard_per_card * over
        else:
            discard_penalty = params.discard_per_card

        buildings = state.buildings_by_color[p0_color]
        owned_tiles = set()
        for n in buildings[SETTLEMENT] + buildings[CITY]:
            owned_tiles.update(state.board.map.adjacent_tiles[n])

        num_buildable_nodes = len(state.board.buildable_node_ids(p0_color))
        longest_road_factor = w["longest_road"] if num_buildable_nodes == 0 else 0.1

        best_enemy_vps = max(_vps(state, c) for c in state.colors if c != p0_color)

        vps = state.player_state[f"{key}_VICTORY_POINTS"]
        if params.hidden_vps:
            hidden = state.player_state[f"{key}_ACTUAL_VICTORY_POINTS"] - vps
            vps += params.hidden_vps * hidden
        if params.tempo:
            n = len(state.colors)
            rates = [n * sample[f"EFFECTIVE_P0_{r}_PRODUCTION"] for r in RESOURCES]
            hand_cards = [hand[f"P0_{r}_IN_HAND"] for r in RESOURCES]
            worth = None
            if (
                params.settlement_worth != 1.0
                and state.player_state[f"{key}_SETTLEMENTS_AVAILABLE"]
            ):
                worth = {
                    "settlement": params.settlement_worth,
                    "far_settlement": 0.9 * params.settlement_worth,
                    "city": 2.0 - params.settlement_worth,
                }
            tempo = hand_tempo(game, p0_color, hand_cards, rates, worth)
            if num_in_hand > state.discard_limit:
                # A 7 before our next turn (about 1 - (5/6)^(n-1)) costs half.
                tempo *= 1 - 0.5 * (1 - (5 / 6) ** (n - 1))
            vps += params.tempo * tempo
        if params.lr_race and not state.player_state[f"{key}_HAS_ROAD"]:
            holder_length = max(
                (
                    state.player_state[f"{player_key(state, c)}_LONGEST_ROAD_LENGTH"]
                    for c in state.colors
                    if state.player_state[f"{player_key(state, c)}_HAS_ROAD"]
                ),
                default=4,
            )
            needed = max(holder_length + 1, 5) - longest_road_length
            vps += params.lr_race * 2 * 0.6 ** max(needed, 0)

        return float(
            vps * w["public_vps"]
            + best_enemy_vps * params.enemy_vps
            + production * w["production"]
            + enemy_production * w["enemy_production"]
            + reachable_0 * w["reachable_production_0"]
            + reachable_1 * w["reachable_production_1"]
            + hand_synergy * w["hand_synergy"]
            + num_buildable_nodes * w["buildable_nodes"]
            + len(owned_tiles) * w["num_tiles"]
            + num_in_hand * w["hand_resources"]
            + discard_penalty
            + longest_road_length * longest_road_factor
            + player_num_dev_cards(state, p0_color) * w["hand_devs"]
            + get_played_dev_cards(state, p0_color, "KNIGHT") * w["army_size"]
        )

    return fn


def leader_robber_actions(game, actions):
    """Keep one robber move: the one that hurts the points leader most.

    Replaces the stock pruning, which always aimed at the first other seat.
    Ties on points go to the bigger producer; the victim stolen from is the
    leader whenever they touch the chosen tile.
    """
    me = game.state.current_color()
    robber_moves = [a for a in actions if a.action_type == ActionType.MOVE_ROBBER]
    if not robber_moves:
        return actions

    sample = _production(game, me)
    colors = game.state.colors
    start = colors.index(me)

    def threat(i):
        color = colors[(start + i) % len(colors)]
        return (_vps(game.state, color), value_production(sample, f"P{i}", False))

    order = sorted(range(1, len(colors)), key=threat, reverse=True)
    board_map = game.state.board.map

    for i in order:
        target = colors[(start + i) % len(colors)]
        target_tiles = set()
        for node in get_player_buildings(
            game.state, target, SETTLEMENT
        ) + get_player_buildings(game.state, target, CITY):
            target_tiles.update(board_map.adjacent_tiles[node])
        candidates = [
            a for a in robber_moves if board_map.tiles[a.value[0]] in target_tiles
        ]
        if not candidates:
            continue

        def impact(action):
            after = game.copy()
            after.state.board.robber_coordinate = action.value[0]
            s = _production(after, me)
            return value_production(s, f"P{i}", False) - value_production(s, "P0")

        # Lowest leader production left (and least self-harm) wins; among
        # moves on that tile, steal from the leader.
        ranked = sorted(candidates, key=impact)
        best_coordinate = ranked[0].value[0]
        on_tile = [a for a in candidates if a.value[0] == best_coordinate]
        chosen = next((a for a in on_tile if a.value[1] == target), on_tile[0])
        return [a for a in actions if a.action_type != ActionType.MOVE_ROBBER] + [
            chosen
        ]

    return actions


class StrongCatanatron(AlphaBetaPlayer):
    """Catanatron that hunts the leader with the robber, searches a move
    deeper, and drives a harder bargain in trades, especially with whoever
    is winning.

    It also weighs resources by how scarce they are on the board and
    counts its own hidden Victory Point cards (at half a point), two habits
    of strong human players.

    It trades warily (players/trade_tempo.py): a trade is judged by how
    much sooner it lets each side build, and the partner's gain is weighed
    by their chance of winning, so it stops feeding whoever is ahead.

    And it values its hand by how soon it lets it build (the tempo term),
    so it saves toward what it can almost afford instead of frittering
    cards away.

    Each habit was measured against three of the version before it, where
    an equally strong bot wins 25%: scarcity and hidden points 33.6%, wary
    trading 29.9%, exact chance nodes 28.7%, tempo 33.4%.

    It doesn't peek: it counts cards like a careful human and never sees
    other players' hands or development cards (24.3% vs the peeking
    version, i.e. no cost).
    """

    LABEL = "Catanatron+"

    @dataclass(frozen=True)
    class Params(AlphaBetaPlayer.Params):
        depth: int = 3
        prunning: bool = True

    use_value_function = True
    trade_fairness = 0.5  # only used when not trading warily
    wary_trading = True
    #: Decide from what this seat could know: tracked resource hands and a
    #: fair deal of opponents' development cards (players/card_counting.py).
    count_cards = True
    strong: StrongParams = StrongParams()

    def value_function(self, game, p0_color):
        return strong_value_fn(self.strong)(game, p0_color)

    def get_actions(self, game):
        if not self.params.prunning:
            return game.playable_actions
        moving_robber = any(
            a.action_type == ActionType.MOVE_ROBBER for a in game.playable_actions
        )
        if self.strong.robber == "first" or not moving_robber:
            return list_prunned_actions(game)
        return leader_robber_actions(game, game.playable_actions)


def _variant(
    name, trade_fairness=None, depth=2, wary=False, count_cards=False, **changes
):
    strong = replace(StrongParams(), **changes)
    params_cls = dataclass(frozen=True)(
        type(
            "Params",
            (StrongCatanatron.Params,),
            {"__annotations__": {"depth": int}, "depth": depth},
        )
    )
    return type(
        name,
        (StrongCatanatron,),
        {
            "strong": strong,
            "trade_fairness": trade_fairness,
            "wary_trading": wary,
            "count_cards": count_cards,
            "Params": params_cls,
        },
    )


def variants():
    """Named configurations for the benchmark, one switch at a time."""
    stock = dict(
        enemies="next",
        robber="first",
        enemy_vps=0.0,
        discard_per_card=-5.0,
        hidden_vps=0.0,
        port_2to1=0.0,
        port_3to1=0.0,
        scarcity=0.0,
        number_spread=0.0,
        variety=4.0,
        tempo=0.0,
        target=0.0,
        settlement_worth=1.0,
        lr_race=0.0,
        deny=0.0,
        deny_ports=0.0,
    )
    # Human-strategy terms, each on top of the earlier Catanatron+ at depth 2
    # (so screening is fast); H_BASE is the reference to beat. Measured
    # against 3x CATANATRON, 1200 games, seed 20000:
    #   H_BASE 33.0%, H_HIDDEN 34.9%, H_HIDDEN_HALF 35.1%, H_PORTS 32.6%,
    #   H_PORTS_BIG 32.2%, H_SCARCITY 37.8%, H_SPREAD 31.4%, H_VARIETY 31.7%,
    #   H_SCARCITY_HALF 36.0%, H_SCARCITY_15 35.9%, H_SCARCITY_2 32.8%,
    #   H_SCARCITY_HIDDEN 36.7%.
    plus = {**stock, "robber": "leader"}
    human = {
        "H_BASE": {},
        "H_HIDDEN": {"hidden_vps": 1.0},
        "H_HIDDEN_HALF": {"hidden_vps": 0.5},
        "H_PORTS": {"port_2to1": 0.25, "port_3to1": 0.08},
        "H_PORTS_BIG": {"port_2to1": 0.5, "port_3to1": 0.15},
        "H_SCARCITY": {"scarcity": 1.0},
        "H_SPREAD": {"number_spread": 0.25},
        "H_VARIETY": {"variety": 8.0},
        "H_SCARCITY_HALF": {"scarcity": 0.5},
        "H_SCARCITY_15": {"scarcity": 1.5},
        "H_SCARCITY_2": {"scarcity": 2.0},
        "H_SCARCITY_HIDDEN": {"scarcity": 1.0, "hidden_vps": 0.5},
    }
    named = {
        name: _variant(name, trade_fairness=0.5, **{**plus, **change})
        for name, change in human.items()
    }
    # Finalists at full strength (depth 3), against 3x the earlier
    # Catanatron+ (1200 games, seed 30000): P_SCARCE 25.9%,
    # P_SCARCE_HIDDEN 33.6% (now the default).
    for name, change in {
        "P_SCARCE": {"scarcity": 1.0},
        "P_SCARCE_HIDDEN": {"scarcity": 1.0, "hidden_vps": 0.5},
    }.items():
        named[name] = _variant(name, trade_fairness=0.5, depth=3, **{**plus, **change})
    # Planning terms and a strategy video's advice, on the previous
    # Catanatron+ (no tempo) at depth 2; T_BASE is the reference. Against
    # 3x CATANATRON, 1200 games, seed 80000: T_BASE 54.1%, T_TEMPO_01 55.6%,
    # T_TEMPO_02 60.7%, T_TEMPO_05 52.4%, T_TARGET 55.5%, T_TEMPO_TARGET
    # 60.7%, T_SETTLE_FIRST 59.9%, T_LR 35.9%, T_TEMPO_LR 58.5%.
    # P_TEMPO (depth 3, tempo 0.2, now the default) won 33.4% against 3x
    # the previous Catanatron+ (seed 90000).
    for name, change in {
        "T_BASE": {},
        "T_TEMPO_02": {"tempo": 0.2},
        "T_TEMPO_05": {"tempo": 0.5},
        "T_TARGET": {"target": 0.3},
        "T_TEMPO_TARGET": {"tempo": 0.2, "target": 0.3},
        "T_SETTLE_FIRST": {"tempo": 0.2, "settlement_worth": 1.3},
        "T_LR": {"lr_race": 0.3},
        "T_TEMPO_01": {"tempo": 0.1},
        "T_TEMPO_LR": {"tempo": 0.2, "lr_race": 0.05},
    }.items():
        named[name] = _variant(name, depth=2, wary=True, **{"tempo": 0.0, **change})
    named["P_TEMPO"] = _variant("P_TEMPO", depth=3, wary=True, tempo=0.2)
    # Denial (where opponents are heading, ports included), on today's
    # Catanatron+ at depth 2; D_BASE is the reference. No effect. Against
    # 3x CATANATRON (1200 games, seed 80000): D_BASE 59.1%, D_DENY_05 58.0%,
    # D_DENY_1 58.1%, D_DENY_2 58.3%, D_DENY_PORTS 57.9%. Against 3x
    # PORT_RUNNER (seed 81000): D_BASE 24.1%, D_DENY_1 23.9%,
    # D_DENY_PORTS 24.2%.
    for name, change in {
        "D_BASE": {},
        "D_DENY_05": {"deny": 0.5},
        "D_DENY_1": {"deny": 1.0},
        "D_DENY_2": {"deny": 2.0},
        "D_DENY_PORTS": {"deny": 1.0, "deny_ports": 1.0},
    }.items():
        named[name] = _variant(name, depth=2, wary=True, **change)
    # An opponent that plays like the human's sheep-port game: it heads for
    # the best spot in reach, and ports that suit its production.
    named["PORT_RUNNER"] = _variant(
        "PORT_RUNNER", depth=2, wary=True, target=0.5, target_ports=2.0
    )
    # Tuned by win rate (catanatron.learn.tune): production in points (0.3
    # of a point per unit, stock 1e8 is a tie-breaker) and half the tempo.
    # Screened at depth 2 vs 3x D_BASE: +5.1 points on seeds 100000, +0.2 on
    # seeds 110000. At depth 3 vs 3x STRONG (2000 games, seed 120000): 25.2%,
    # no better. Off.
    named["P_PROD"] = _variant(
        "P_PROD",
        depth=3,
        wary=True,
        tempo=0.1,
        weights={**DEFAULT_WEIGHTS, "production": 9e13, "enemy_production": -9e13},
    )
    # Card counting (players/card_counting.py): decide from the likeliest
    # hands given what the seat has seen, instead of everyone's real cards,
    # and a fair deal of their development cards. P_COUNT (depth 3) vs 3x
    # STRONG, which peeks: 24.3% [22.0, 26.8], 1200 games, seed 130000:
    # fair play costs nothing measurable. Now the default; STRONG_PEEK is
    # the previous Catanatron+.
    named["STRONG_PEEK"] = _variant("STRONG_PEEK", depth=3, wary=True)
    named["C_BASE"] = _variant("C_BASE", depth=2, wary=True)
    named["C_COUNT"] = _variant("C_COUNT", depth=2, wary=True, count_cards=True)
    named["P_COUNT"] = _variant("P_COUNT", depth=3, wary=True, count_cards=True)
    # The previous Catanatron+, for measuring against.
    named["STRONG_NO_TEMPO"] = _variant(
        "STRONG_NO_TEMPO", depth=3, wary=True, tempo=0.0
    )
    # Wary trading (trade_tempo) on top of the previous Catanatron+
    # (P_SCARCE_HIDDEN): 29.9% vs 3x it, 1200 games, seed 40000.
    named["W_PLUS"] = _variant(
        "W_PLUS",
        trade_fairness=0.5,
        depth=3,
        wary=True,
        **{**plus, "scarcity": 1.0, "hidden_vps": 0.5},
    )
    # The previous Catanatron+ with the old, broken chance nodes in its
    # search (dev-card peeking, random roll branches).
    named["STRONG_OLD"] = type(
        "STRONG_OLD",
        (StrongCatanatron,),
        {
            "exact_outcomes": False,
            "count_cards": False,
            "strong": replace(StrongParams(), tempo=0.0),
        },
    )
    return named | {
        # Should match plain Catanatron (sanity check for the harness).
        "S_STOCK": _variant("S_STOCK", **stock),
        "S_ROBBER": _variant("S_ROBBER", **{**stock, "robber": "leader"}),
        "S_ENEMIES_ALL": _variant("S_ENEMIES_ALL", **{**stock, "enemies": "all"}),
        "S_ENEMIES_LEADER": _variant(
            "S_ENEMIES_LEADER", **{**stock, "enemies": "leader"}
        ),
        "S_ENEMY_VPS": _variant("S_ENEMY_VPS", **{**stock, "enemy_vps": -1e13}),
        "S_FAIR_TRADES": _variant("S_FAIR_TRADES", trade_fairness=1.0, **stock),
        "S_ROBBER_LENIENT": _variant(
            "S_ROBBER_LENIENT", trade_fairness=0.5, **{**stock, "robber": "leader"}
        ),
        "S_ROBBER_D3": _variant(
            "S_ROBBER_D3", depth=3, **{**stock, "robber": "leader"}
        ),
        "S_ROBBER_D4": _variant(
            "S_ROBBER_D4", depth=4, **{**stock, "robber": "leader"}
        ),
        "S_DISCARD": _variant(
            "S_DISCARD", **{**stock, "discard_per_card": -1e3, "discard_scaled": True}
        ),
    }
