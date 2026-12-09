"""Card counting: what a player can know about everyone's cards.

Catan hides hands, but almost every change to them happens in the open:
dice payouts, builds, purchases, bank and player trades, discards, Year of
Plenty, Monopoly. The one move that hides a card is a robber steal, and only
from the players not involved: the thief and the victim both see the card.

A ``CardCounter`` follows a game from one seat and keeps every combination
of hands the table could hold, given what that seat has seen, with how
likely each one is. A steal the seat didn't see splits each combination
into one per resource the victim might have lost, weighted by how many of
it they held. Public moves shift every combination the same way, and drop
any that would leave someone with a negative count: a player spending ore
proves they had it. The true hands are always among the combinations.

Development cards need no bookkeeping: how many each player holds and
every card played are public, and nothing else is ever revealed, so the
cards a seat hasn't seen (the deck and the other players' hands) are one
pool, any arrangement of it equally likely. The only exception is a win:
nobody can be holding enough Victory Point cards to have already won,
since they would have claimed it on their turn.

``perceived_game`` gives a copy of the game in which the other players
hold the most likely resource combination and a fair deal of development
cards from the unseen pool (the deck reshuffled from what's left), so a
bot can search, trade and rob from what it could know rather than from a
peek: it can't foresee an opponent's knight, or count their hidden points.

The counter is rebuilt from the game's action log when it has to be (the
web server builds a fresh player on every request), and otherwise just
reads the moves made since it last looked.
"""

import random
from collections import defaultdict

from catanatron.apply_action import apply_action
from catanatron.models.decks import starting_devcard_bank
from catanatron.models.enums import (
    DEVELOPMENT_CARDS,
    RESOURCES,
    VICTORY_POINT,
    ActionType,
)
from catanatron.state import State

#: Combinations kept at most; the least likely are dropped beyond this.
MAX_WORLDS = 3000


class CardCounter:
    def __init__(self, color):
        self.color = color
        self._game_id = None
        self._seen = 0
        self._last_record = None
        self._shadow = None
        self.worlds = None  # {(hand per seat, ...): probability}
        #: How often a public move ruled out every combination. Only
        #: possible after MAX_WORLDS pruned the true one; should stay 0.
        self.contradictions = 0

    # --- Following the game -------------------------------------------------

    def update(self, game):
        records = game.state.action_records
        stale = (
            self._shadow is None
            or self._game_id != game.id
            or self._seen > len(records)
            or (
                self._seen
                and records[self._seen - 1] is not self._last_record
                and records[self._seen - 1] != self._last_record
            )
        )
        if stale:
            self._reset(game)
        for record in records[self._seen :]:
            self._apply(record)
        self._seen = len(records)
        self._last_record = records[-1] if records else None
        return self

    def _reset(self, game):
        state = game.state
        shadow = State(
            list(state.players),
            state.board.map,
            discard_limit=state.discard_limit,
            friendly_robber=state.friendly_robber,
            starting_cards_from_both=state.starting_cards_from_both,
            rng=random.Random(0),
        )
        # Seat order is part of the record; the new State shuffled its own.
        shadow.players = list(state.players)
        shadow.colors = state.colors
        shadow.color_to_index = dict(state.color_to_index)
        self._shadow = shadow
        self._game_id = game.id
        self._seen = 0
        self._last_record = None
        self.contradictions = 0
        self.worlds = {tuple((0,) * 5 for _ in state.colors): 1.0}

    def _hands(self):
        ps = self._shadow.player_state
        return [
            tuple(ps[f"P{i}_{r}_IN_HAND"] for r in RESOURCES)
            for i in range(len(self._shadow.colors))
        ]

    def _apply(self, record):
        before = self._hands()
        apply_action(self._shadow, record.action, record)
        after = self._hands()

        action = record.action
        if (
            action.action_type == ActionType.MOVE_ROBBER
            and action.value[1] is not None
            and record.result is not None
            and self.color not in (action.color, action.value[1])
        ):
            index = self._shadow.color_to_index
            self._unseen_steal(index[action.color], index[action.value[1]])
            return

        diff = [
            tuple(a - b for a, b in zip(hand_after, hand_before))
            for hand_after, hand_before in zip(after, before)
        ]
        if any(any(d) for d in diff):
            self._public_change(diff)

        index = self._shadow.color_to_index
        if action.action_type == ActionType.OFFER_TRADE:
            seat = index[action.color]
            offered = action.value[:5]
            self._filter_worlds(
                lambda w: all(w[seat][r] >= offered[r] for r in range(5))
            )
        elif action.action_type == ActionType.ACCEPT_TRADE:
            seat = index[action.color]
            asked = action.value[5:10]
            self._filter_worlds(
                lambda w: all(w[seat][r] >= asked[r] for r in range(5))
            )
        elif action.action_type == ActionType.PLAY_MONOPOLY:
            seat = index[action.color]
            r = RESOURCES.index(action.value)
            self._filter_worlds(
                lambda w: all(
                    w[s][r] == 0 for s in range(len(w)) if s != seat
                )
            )

    def _filter_worlds(self, predicate):
        kept = {w: p for w, p in self.worlds.items() if predicate(w)}
        if kept:
            if len(kept) != len(self.worlds):
                self._set(kept)
        else:
            self.contradictions += 1

    def _public_change(self, diff):
        shifted = {}
        for world, weight in self.worlds.items():
            new = tuple(
                tuple(c + d for c, d in zip(hand, delta))
                for hand, delta in zip(world, diff)
            )
            if all(c >= 0 for hand in new for c in hand):
                shifted[new] = shifted.get(new, 0.0) + weight
        if not shifted:
            # Can't happen unless MAX_WORLDS pruned the truth. Keep going on
            # the closest guess rather than fail the game.
            self.contradictions += 1
            for world, weight in self.worlds.items():
                new = tuple(
                    tuple(max(c + d, 0) for c, d in zip(hand, delta))
                    for hand, delta in zip(world, diff)
                )
                shifted[new] = shifted.get(new, 0.0) + weight
        self._set(shifted)

    def _unseen_steal(self, thief, victim):
        split = defaultdict(float)
        for world, weight in self.worlds.items():
            hand = world[victim]
            size = sum(hand)
            if size == 0:
                continue  # they had a card to steal, so this wasn't the hand
            for r, count in enumerate(hand):
                if not count:
                    continue
                new = list(world)
                new[victim] = hand[:r] + (count - 1,) + hand[r + 1 :]
                got = world[thief]
                new[thief] = got[:r] + (got[r] + 1,) + got[r + 1 :]
                split[tuple(new)] += weight * count / size
        if split:
            self._set(split)
        else:
            self.contradictions += 1

    def _set(self, worlds):
        if len(worlds) > MAX_WORLDS:
            kept = sorted(worlds.items(), key=lambda kv: kv[1], reverse=True)
            worlds = dict(kept[:MAX_WORLDS])
        total = sum(worlds.values())
        self.worlds = {w: p / total for w, p in worlds.items()}

    # --- What the seat believes ---------------------------------------------

    def most_likely(self):
        """The likeliest hands, one 5-tuple (RESOURCES order) per seat."""
        return max(self.worlds.items(), key=lambda kv: (kv[1], kv[0]))[0]

    def expected_hand(self, color):
        """Expected count of each resource in ``color``'s hand."""
        seat = self._shadow.color_to_index[color]
        expected = [0.0] * 5
        for world, p in self.worlds.items():
            for r, count in enumerate(world[seat]):
                expected[r] += p * count
        return expected

    def certainty(self):
        """Probability of the likeliest combination (1.0 = knows every hand)."""
        return max(self.worlds.values())


def perceived_game(game, counter):
    """A copy of ``game`` as ``counter``'s seat could picture it: the other
    seats hold the likeliest resource hands and a fair deal of development
    cards. Hand sizes, played cards and the bank are unchanged (all public).
    """
    counter.update(game)
    copy = game.copy()
    state = copy.state
    ps = state.player_state
    own = state.color_to_index[counter.color]
    for seat, hand in enumerate(counter.most_likely()):
        if seat == own:
            continue
        for r, count in zip(RESOURCES, hand):
            ps[f"P{seat}_{r}_IN_HAND"] = count
    _deal_development_cards(game, state, own)
    return copy


def _deal_development_cards(game, state, own):
    ps = state.player_state
    seats = range(len(state.colors))
    unseen = list(starting_devcard_bank())
    for card in DEVELOPMENT_CARDS:
        known = ps[f"P{own}_{card}_IN_HAND"] + sum(
            ps[f"P{seat}_PLAYED_{card}"] for seat in seats
        )
        for _ in range(known):
            unseen.remove(card)

    # Seeded by the decision, not the game's random stream, so looking
    # doesn't change how the game plays out. Prefer game.seed over game.id
    # so two runs with the same seed stay reproducible.
    seed_key = game.seed if game.seed is not None else game.id
    rng = random.Random(f"{seed_key}-{len(state.action_records)}-{own}")
    rng.shuffle(unseen)
    others = [seat for seat in seats if seat != own]
    held = {
        seat: sum(ps[f"P{seat}_{card}_IN_HAND"] for card in DEVELOPMENT_CARDS)
        for seat in others
    }
    dealt = {}
    for seat in others:
        dealt[seat], unseen = unseen[: held[seat]], unseen[held[seat] :]
    # Nobody sits on enough hidden points to have won already.
    rooms = {
        seat: max(game.vps_to_win - 1 - ps[f"P{seat}_VICTORY_POINTS"], 0)
        for seat in others
    }
    for seat in others:
        hand = dealt[seat]
        while hand.count(VICTORY_POINT) > rooms[seat]:
            i = hand.index(VICTORY_POINT)
            swap = next((k for k, c in enumerate(unseen) if c != VICTORY_POINT), None)
            if swap is not None:
                hand[i], unseen[swap] = unseen[swap], hand[i]
                continue
            swapped = False
            for other in others:
                if other == seat or dealt[other].count(VICTORY_POINT) >= rooms[other]:
                    continue
                k = next(
                    (idx for idx, c in enumerate(dealt[other]) if c != VICTORY_POINT),
                    None,
                )
                if k is not None:
                    hand[i], dealt[other][k] = dealt[other][k], hand[i]
                    swapped = True
                    break
            if not swapped:
                break

    for seat in others:
        for card in DEVELOPMENT_CARDS:
            count = dealt[seat].count(card)
            ps[f"P{seat}_{card}_IN_HAND"] = count
            if card != VICTORY_POINT:
                ps[f"P{seat}_{card}_OWNED_AT_START"] = count > 0
        ps[f"P{seat}_ACTUAL_VICTORY_POINTS"] = ps[f"P{seat}_VICTORY_POINTS"] + dealt[
            seat
        ].count(VICTORY_POINT)
    state.development_listdeck = unseen
