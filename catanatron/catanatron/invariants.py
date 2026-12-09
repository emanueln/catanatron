"""Rules that must hold in every reachable game state.

``check_invariants(game)`` returns a list of human-readable violations (empty
when the state is sound). The checks recompute things from scratch, from the
board and the hands, rather than trusting the engine's own caches, so they
catch bookkeeping that drifts: cards created or lost, pieces miscounted,
Longest Road or Largest Army held by the wrong player, victory points that
don't add up, buildings that break the distance rule, roads floating free.

Used by ``python -m catanatron.fuzz`` and tests/test_invariants.py.
"""

from collections import Counter, defaultdict
from typing import List

from catanatron.models.board import STATIC_GRAPH
from catanatron.models.decks import starting_devcard_bank, starting_resource_bank
from catanatron.models.enums import (
    CITY,
    DEVELOPMENT_CARDS,
    RESOURCES,
    SETTLEMENT,
    VICTORY_POINT,
    ActionPrompt,
)

PIECES = {"ROADS": 15, "SETTLEMENTS": 5, "CITIES": 4}


def check_invariants(game) -> List[str]:
    state = game.state
    problems: List[str] = []
    ps = state.player_state

    def key(color):
        return f"P{state.color_to_index[color]}"

    # --- Resource cards: bank + hands is always 19 of each, never negative.
    bank = state.resource_freqdeck
    for i, resource in enumerate(RESOURCES):
        held = [ps[f"{key(c)}_{resource}_IN_HAND"] for c in state.colors]
        if bank[i] < 0 or any(h < 0 for h in held):
            problems.append(f"negative {resource}: bank {bank[i]}, hands {held}")
        total = bank[i] + sum(held)
        if total != starting_resource_bank()[i]:
            problems.append(f"{resource} total is {total}, not 19")

    # --- Development cards: deck + hands + played is the starting deck.
    deck = Counter(state.development_listdeck)
    for card, count in Counter(starting_devcard_bank()).items():
        in_hands = sum(ps[f"{key(c)}_{card}_IN_HAND"] for c in state.colors)
        played = sum(ps[f"{key(c)}_PLAYED_{card}"] for c in state.colors)
        if deck[card] + in_hands + played != count:
            problems.append(
                f"{card}: deck {deck[card]} + hands {in_hands} + played {played}"
                f" != {count}"
            )
        if any(ps[f"{key(c)}_{card}_IN_HAND"] < 0 for c in state.colors):
            problems.append(f"negative {card} in a hand")

    # --- Pieces on the board match supply and the per-color caches.
    board = state.board
    roads = defaultdict(set)  # color -> {frozenset(edge)}
    for edge, color in board.roads.items():
        roads[color].add(frozenset(edge))
    on_board = defaultdict(lambda: defaultdict(list))
    for node, (color, kind) in board.buildings.items():
        on_board[color][kind].append(node)
    for color in state.colors:
        counts = {
            "ROADS": len(roads[color]),
            "SETTLEMENTS": len(on_board[color][SETTLEMENT]),
            "CITIES": len(on_board[color][CITY]),
        }
        for piece, built in counts.items():
            left = ps[f"{key(color)}_{piece}_AVAILABLE"]
            if built + left != PIECES[piece]:
                problems.append(
                    f"{color.value} {piece.lower()}: {built} built + {left} left"
                    f" != {PIECES[piece]}"
                )
        for kind in (SETTLEMENT, CITY):
            cached = sorted(state.buildings_by_color[color][kind])
            if cached != sorted(on_board[color][kind]):
                problems.append(
                    f"{color.value} {kind} cache {cached} != board"
                    f" {sorted(on_board[color][kind])}"
                )

    # --- Distance rule, and every road touches its owner's network.
    for node in board.buildings:
        for neighbor in STATIC_GRAPH.neighbors(node):
            if neighbor in board.buildings and neighbor > node:
                problems.append(f"buildings at adjacent nodes {node} and {neighbor}")
    for color in state.colors:
        owned_nodes = set(on_board[color][SETTLEMENT]) | set(on_board[color][CITY])
        road_nodes = set().union(*roads[color]) if roads[color] else set()
        for node in owned_nodes:
            if not state.is_initial_build_phase and node not in road_nodes:
                problems.append(f"{color.value} building at {node} has no road")
        # A road always touches its owner's building or another of their
        # roads. (It may only connect through a node an opponent has since
        # settled: that strands it legally. New roads are held to the
        # stricter rule in check_action.)
        for edge in roads[color]:
            if not any(
                n in owned_nodes or any(o != edge and n in o for o in roads[color])
                for n in edge
            ):
                problems.append(f"{color.value} road {tuple(edge)} is disconnected")

    # --- Robber sits on a land tile.
    if board.robber_coordinate not in board.map.land_tiles:
        problems.append(f"robber off the land: {board.robber_coordinate}")

    # --- Longest Road, recomputed from the roads.
    lengths = {c: _longest_road(board, roads[c], c) for c in state.colors}
    for color in state.colors:
        stored = ps[f"{key(color)}_LONGEST_ROAD_LENGTH"]
        if stored != lengths[color]:
            problems.append(
                f"{color.value} longest road stored {stored}, actual {lengths[color]}"
            )
    road_holders = [c for c in state.colors if ps[f"{key(c)}_HAS_ROAD"]]
    best = max(lengths.values())
    if len(road_holders) > 1:
        problems.append(f"several Longest Road holders: {road_holders}")
    elif road_holders:
        holder = road_holders[0]
        if lengths[holder] < 5 or lengths[holder] < best:
            problems.append(
                f"{holder.value} holds Longest Road with {lengths[holder]};"
                f" lengths {_by_value(lengths)}"
            )
    elif best >= 5 and sum(1 for v in lengths.values() if v == best) == 1:
        problems.append(f"nobody holds Longest Road; lengths {_by_value(lengths)}")

    # --- Largest Army.
    knights = {c: ps[f"{key(c)}_PLAYED_KNIGHT"] for c in state.colors}
    army_holders = [c for c in state.colors if ps[f"{key(c)}_HAS_ARMY"]]
    most = max(knights.values())
    if len(army_holders) > 1:
        problems.append(f"several Largest Army holders: {army_holders}")
    elif army_holders:
        holder = army_holders[0]
        if knights[holder] < 3 or knights[holder] < most:
            problems.append(
                f"{holder.value} holds Largest Army with {knights[holder]};"
                f" knights {_by_value(knights)}"
            )
    elif most >= 3:
        problems.append(f"nobody holds Largest Army; knights {_by_value(knights)}")

    # --- Victory points add up.
    for color in state.colors:
        k = key(color)
        public = (
            len(on_board[color][SETTLEMENT])
            + 2 * len(on_board[color][CITY])
            + 2 * ps[f"{k}_HAS_ROAD"]
            + 2 * ps[f"{k}_HAS_ARMY"]
        )
        actual = public + ps[f"{k}_{VICTORY_POINT}_IN_HAND"]
        if ps[f"{k}_VICTORY_POINTS"] != public:
            problems.append(
                f"{color.value} visible VPs {ps[f'{k}_VICTORY_POINTS']} != {public}"
            )
        if ps[f"{k}_ACTUAL_VICTORY_POINTS"] != actual:
            problems.append(
                f"{color.value} actual VPs {ps[f'{k}_ACTUAL_VICTORY_POINTS']}"
                f" != {actual}"
            )

    # --- Only the player whose turn it is can win (someone can pass 10
    # off-turn, e.g. inheriting Longest Road, and wins on their own turn).
    winner = game.winning_color()
    turn_color = state.colors[state.current_turn_index]
    if winner is not None and winner != turn_color:
        problems.append(f"{winner.value} won outside their turn")

    # --- The game can always go on.
    if winner is None and not game.playable_actions:
        problems.append(f"no playable actions at prompt {state.current_prompt}")
    if winner is None and state.current_prompt == ActionPrompt.DISCARD:
        if not state.is_discarding:
            problems.append("DISCARD prompt while not discarding")

    return problems


def check_action(game_before, action) -> List[str]:
    """Rules about the move itself, checked against the state before it."""
    from catanatron.models.enums import ActionType

    problems = []
    if action.action_type == ActionType.BUILD_ROAD:
        board = game_before.state.board
        color = action.color
        mine = {frozenset(e) for e, c in board.roads.items() if c == color}
        ok = False
        for node in action.value:
            building = board.buildings.get(node)
            if building is not None and building[0] == color:
                ok = True
            elif building is None and any(node in e for e in mine):
                ok = True
        if not ok:
            problems.append(
                f"{color.value} road {action.value} connects to nothing of theirs"
                " (or only through an opponent's building)"
            )
    return problems


def _enemy_at(board, node, color):
    building = board.buildings.get(node)
    return building is not None and building[0] != color


def _longest_road(board, edges, color):
    """Longest trail (no edge twice) through ``edges``, not passing through
    a node with an opponent's building (a route may end there)."""
    if not edges:
        return 0
    adjacency = defaultdict(list)
    for edge in edges:
        a, b = tuple(edge)
        adjacency[a].append((b, edge))
        adjacency[b].append((a, edge))

    best = 0

    def walk(node, used):
        nonlocal best
        best = max(best, len(used))
        for neighbor, edge in adjacency[node]:
            if edge in used:
                continue
            used.add(edge)
            if _enemy_at(board, neighbor, color):
                best = max(best, len(used))
            else:
                walk(neighbor, used)
            used.remove(edge)

    for start in adjacency:
        walk(start, set())
    return best


def _by_value(mapping):
    return {c.value: v for c, v in mapping.items()}
