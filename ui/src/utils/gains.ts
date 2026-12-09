import type { Color, GameState, ResourceCard } from "./api.types";
import { RESOURCE_ORDER } from "./resources";

export type PlayerGain = {
  /** Exact cards, when both states show this hand. */
  cards: Partial<Record<ResourceCard, number>> | null;
  count: number;
};

export type RollGains = {
  stateIndex: number;
  /** Null when the cards came from a starting settlement, not a roll. */
  dice: [number, number] | null;
  byColor: Partial<Record<Color, PlayerGain>>;
};

/**
 * What each player collected from the roll (or starting settlement) that
 * turned `prev` into `next`, by comparing hands. Null unless `next` is
 * exactly one such action on from `prev`.
 */
export function computeRollGains(
  prev: GameState | null,
  next: GameState | null,
): RollGains | null {
  if (!prev || !next || next.state_index !== prev.state_index + 1) return null;
  if (prev.game?.id !== next.game?.id) return null;
  const last = next.action_records[next.action_records.length - 1];
  if (!last) return null;
  const isRoll = last[0][1] === "ROLL";
  const isStartingCards = last[0][1] === "BUILD_SETTLEMENT" && Array.isArray(last[1]);
  if (!isRoll && !isStartingCards) return null;
  const dice = isRoll ? (last[1] as [number, number]) : null;

  const byColor: Partial<Record<Color, PlayerGain>> = {};
  next.colors.forEach((color, i) => {
    const key = `P${i}`;
    const a = prev.player_state;
    const b = next.player_state;
    if (b[`${key}_WOOD_IN_HAND`] !== undefined && a[`${key}_WOOD_IN_HAND`] !== undefined) {
      const cards: Partial<Record<ResourceCard, number>> = {};
      let count = 0;
      RESOURCE_ORDER.forEach((r) => {
        const d = b[`${key}_${r}_IN_HAND`] - a[`${key}_${r}_IN_HAND`];
        if (d > 0) {
          cards[r] = d;
          count += d;
        }
      });
      if (count > 0) byColor[color] = { cards, count };
    } else {
      const before = a[`${key}_NUM_RESOURCES_IN_HAND`];
      const after = b[`${key}_NUM_RESOURCES_IN_HAND`];
      if (before !== undefined && after !== undefined && after > before) {
        byColor[color] = { cards: null, count: after - before };
      }
    }
  });
  return { stateIndex: next.state_index, dice, byColor };
}

export function lastRoll(gameState: GameState): { dice: [number, number]; color: Color; index: number } | null {
  for (let i = gameState.action_records.length - 1; i >= 0; i--) {
    const [action, result] = gameState.action_records[i];
    if (action[1] === "ROLL") {
      return { dice: result as [number, number], color: action[0], index: i };
    }
  }
  return null;
}
