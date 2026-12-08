import type { Color, GameState, ResourceCard } from "./api.types";
import { RESOURCE_ORDER } from "./resources";

export type PlayerStats = {
  /** Cards collected from dice rolls (bank shortages are not modelled). */
  produced: Record<ResourceCard, number>;
  producedTotal: number;
  robbedOthers: number;
  wasRobbed: number;
  playerTrades: number;
  bankTrades: number;
  devCardsBought: number;
};

export type GameStats = {
  rolls: number;
  /** index = dice sum (2..12) */
  diceCounts: number[];
  byColor: Record<string, PlayerStats>;
};

const WAYS = [0, 0, 1, 2, 3, 4, 5, 6, 5, 4, 3, 2, 1];
export const expectedRolls = (sum: number, rolls: number) => (rolls * WAYS[sum]) / 36;

const coordKey = (c: number[]) => c.join(",");

/** Replays the log to tally the dice and what each player got from them. */
export function computeGameStats(gameState: GameState): GameStats {
  const empty = (): PlayerStats => ({
    produced: { WOOD: 0, BRICK: 0, SHEEP: 0, WHEAT: 0, ORE: 0 },
    producedTotal: 0,
    robbedOthers: 0,
    wasRobbed: 0,
    playerTrades: 0,
    bankTrades: 0,
    devCardsBought: 0,
  });
  const byColor: Record<string, PlayerStats> = {};
  gameState.colors.forEach((c) => (byColor[c] = empty()));

  // Resource tiles by id and coordinate, and the nodes around each tile.
  const tileById = new Map<number, { resource: ResourceCard; number: number; coord: string }>();
  let robber: string | null = null;
  gameState.tiles.forEach(({ coordinate, tile }) => {
    if (tile.type === "RESOURCE_TILE") {
      tileById.set(tile.id, { resource: tile.resource, number: tile.number, coord: coordKey(coordinate) });
    } else if (tile.type === "DESERT") {
      robber = coordKey(coordinate);
    }
  });
  const nodesByTile = new Map<number, number[]>();
  Object.entries(gameState.adjacent_tiles).forEach(([nodeId, tiles]) => {
    tiles.forEach((t) => {
      if ("id" in t) {
        const list = nodesByTile.get(t.id) ?? [];
        list.push(Number(nodeId));
        nodesByTile.set(t.id, list);
      }
    });
  });

  const buildings = new Map<number, { color: Color; city: boolean }>();
  const diceCounts = new Array(13).fill(0);
  let rolls = 0;

  for (const [action, result] of gameState.action_records as [any, any][]) {
    const color: Color = action[0];
    switch (action[1]) {
      case "BUILD_SETTLEMENT":
        buildings.set(action[2], { color, city: false });
        break;
      case "BUILD_CITY":
        buildings.set(action[2], { color, city: true });
        break;
      case "MOVE_ROBBER": {
        robber = coordKey(action[2][0]);
        const victim: Color | null = action[2][1] ?? null;
        if (victim) {
          byColor[color].robbedOthers += 1;
          byColor[victim].wasRobbed += 1;
        }
        break;
      }
      case "CONFIRM_TRADE":
        byColor[color].playerTrades += 1;
        byColor[action[2][10]].playerTrades += 1;
        break;
      case "MARITIME_TRADE":
        byColor[color].bankTrades += 1;
        break;
      case "BUY_DEVELOPMENT_CARD":
        byColor[color].devCardsBought += 1;
        break;
      case "ROLL": {
        const sum = result[0] + result[1];
        diceCounts[sum] += 1;
        rolls += 1;
        if (sum === 7) break;
        tileById.forEach((tile, id) => {
          if (tile.number !== sum || tile.coord === robber) return;
          (nodesByTile.get(id) ?? []).forEach((node) => {
            const b = buildings.get(node);
            if (!b) return;
            const n = b.city ? 2 : 1;
            byColor[b.color].produced[tile.resource] += n;
            byColor[b.color].producedTotal += n;
          });
        });
        break;
      }
    }
  }
  return { rolls, diceCounts, byColor };
}

export function topResource(stats: PlayerStats): ResourceCard | null {
  let best: ResourceCard | null = null;
  RESOURCE_ORDER.forEach((r) => {
    if (stats.produced[r] > 0 && (!best || stats.produced[r] > stats.produced[best])) best = r;
  });
  return best;
}
