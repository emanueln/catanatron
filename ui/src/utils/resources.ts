import type { Color, ResourceCard } from "./api.types";

export const RESOURCE_ORDER: ResourceCard[] = [
  "WOOD",
  "BRICK",
  "SHEEP",
  "WHEAT",
  "ORE",
];

export const RESOURCE_INFO: Record<
  ResourceCard,
  { label: string; icon: string; color: string }
> = {
  WOOD: { label: "Lumber", icon: "🌲", color: "#3d7a37" },
  BRICK: { label: "Brick", icon: "🧱", color: "#c8693f" },
  SHEEP: { label: "Wool", icon: "🐑", color: "#8fc356" },
  WHEAT: { label: "Grain", icon: "🌾", color: "#e2b83e" },
  ORE: { label: "Ore", icon: "🪨", color: "#8b939d" },
};

export const PLAYER_COLOR_HEX: Record<Color, string> = {
  RED: "#d0382b",
  BLUE: "#2f6fd6",
  ORANGE: "#ee8a1c",
  WHITE: "#f7f5ee",
};

export function colorName(color: Color): string {
  return color.charAt(0) + color.slice(1).toLowerCase();
}

/** A 5-length frequency vector (engine order) to a resource => count map. */
export function freqdeckToCounts(deck: number[]): Partial<Record<ResourceCard, number>> {
  const counts: Partial<Record<ResourceCard, number>> = {};
  RESOURCE_ORDER.forEach((resource, i) => {
    if (deck[i] > 0) counts[resource] = deck[i];
  });
  return counts;
}

export function describeCounts(counts: Partial<Record<ResourceCard, number>>): string {
  return RESOURCE_ORDER.filter((r) => counts[r])
    .map((r) => `${counts[r]} ${RESOURCE_INFO[r].icon}`)
    .join(" ");
}

export type Cost = Partial<Record<ResourceCard, number>>;

export const BUILD_COSTS: { key: string; label: string; icon: string; cost: Cost; points: string }[] = [
  { key: "ROAD", label: "Road", icon: "🛤️", cost: { WOOD: 1, BRICK: 1 }, points: "Longest Road: 2 VP" },
  { key: "SETTLEMENT", label: "Settlement", icon: "🏠", cost: { WOOD: 1, BRICK: 1, SHEEP: 1, WHEAT: 1 }, points: "1 VP" },
  { key: "CITY", label: "City", icon: "🏰", cost: { WHEAT: 2, ORE: 3 }, points: "2 VP" },
  { key: "DEVELOPMENT_CARD", label: "Development card", icon: "📜", cost: { SHEEP: 1, WHEAT: 1, ORE: 1 }, points: "Knight, progress or 1 VP" },
];

export function costIcons(cost: Cost): string {
  return RESOURCE_ORDER.filter((r) => cost[r])
    .map((r) => RESOURCE_INFO[r].icon.repeat(cost[r]!))
    .join("");
}
