import type { Color, GameState } from "./api.types";
import { playerKey } from "./stateUtils";

export const PIECES = { ROAD: 15, SETTLEMENT: 5, CITY: 4 } as const;

export type VpBreakdown = {
  settlements: number;
  cities: number;
  longestRoad: boolean;
  largestArmy: boolean;
  /** Victory point cards, when this hand is visible to us. */
  vpCards: number | null;
  total: number;
};

export function vpBreakdown(gameState: GameState, color: Color): VpBreakdown {
  const ps = gameState.player_state;
  const key = playerKey(gameState, color);
  const settlements = PIECES.SETTLEMENT - ps[`${key}_SETTLEMENTS_AVAILABLE`];
  const cities = PIECES.CITY - ps[`${key}_CITIES_AVAILABLE`];
  const longestRoad = !!ps[`${key}_HAS_ROAD`];
  const largestArmy = !!ps[`${key}_HAS_ARMY`];
  const vpCards = ps[`${key}_VICTORY_POINT_IN_HAND`] ?? null;
  const total =
    ps[`${key}_ACTUAL_VICTORY_POINTS`] ?? ps[`${key}_VICTORY_POINTS`];
  return { settlements, cities, longestRoad, largestArmy, vpCards, total };
}

export function describeVps(b: VpBreakdown): string {
  const parts = [];
  if (b.settlements) parts.push(`${b.settlements} settlement${b.settlements > 1 ? "s" : ""} (${b.settlements})`);
  if (b.cities) parts.push(`${b.cities} cit${b.cities > 1 ? "ies" : "y"} (${b.cities * 2})`);
  if (b.longestRoad) parts.push("Longest Road (2)");
  if (b.largestArmy) parts.push("Largest Army (2)");
  if (b.vpCards) parts.push(`${b.vpCards} VP card${b.vpCards > 1 ? "s" : ""} (${b.vpCards})`);
  return parts.join(" + ") || "No points yet";
}

export function piecesLeft(gameState: GameState, color: Color) {
  const ps = gameState.player_state;
  const key = playerKey(gameState, color);
  return {
    roads: ps[`${key}_ROADS_AVAILABLE`] as number,
    settlements: ps[`${key}_SETTLEMENTS_AVAILABLE`] as number,
    cities: ps[`${key}_CITIES_AVAILABLE`] as number,
  };
}
