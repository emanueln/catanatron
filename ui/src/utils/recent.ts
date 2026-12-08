import type { Color, GameState } from "./api.types";
import { getHumanColor } from "./stateUtils";

/** An edge's id in either order, as one key. */
export const edgeKey = ([a, b]: [number, number]) => (a < b ? `${a},${b}` : `${b},${a}`);

export type RecentBuilds = { nodes: Set<number>; edges: Set<string> };

/**
 * What the other players built since the human's last turn ended (or, during
 * setup, since their last placement): the pieces to point out when it is
 * their turn again. Empty with no human at the table.
 */
export function recentBuilds(gameState: GameState): RecentBuilds {
  const nodes = new Set<number>();
  const edges = new Set<string>();
  const human: Color | undefined = getHumanColor(gameState);
  if (!human) return { nodes, edges };
  const records = gameState.action_records;
  let start = 0;
  for (let i = records.length - 1; i >= 0; i--) {
    const [color, type] = records[i][0];
    if (color !== human) continue;
    if (type === "END_TURN" || (gameState.is_initial_build_phase && type === "BUILD_ROAD")) {
      start = i + 1;
      break;
    }
  }
  for (let i = start; i < records.length; i++) {
    const [color, type, value] = records[i][0] as [Color, string, unknown];
    if (color === human) continue;
    if (type === "BUILD_SETTLEMENT" || type === "BUILD_CITY") nodes.add(value as number);
    if (type === "BUILD_ROAD") {
      edges.add(edgeKey(value as [number, number]));
    }
  }
  return { nodes, edges };
}

/** The number that just paid out: the roll of the turn in progress, not a 7. */
export function producingNumber(gameState: GameState): number | null {
  const records = gameState.action_records;
  for (let i = records.length - 1; i >= 0; i--) {
    const [action, result] = records[i];
    if (action[1] === "END_TURN") return null;
    if (action[1] === "ROLL") {
      const [a, b] = result as [number, number];
      return a + b === 7 ? null : a + b;
    }
  }
  return null;
}
