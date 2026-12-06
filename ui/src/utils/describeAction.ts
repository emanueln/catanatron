import type {
  Color,
  GameActionRecord,
  GameState,
  ResourceCard,
} from "./api.types";
import { findTileByCoordinate } from "./promptUtils";
import {
  RESOURCE_INFO,
  colorName,
  describeCounts,
  freqdeckToCounts,
} from "./resources";
import { getHumanColor } from "./stateUtils";

export type LogEntry = { color: Color; who: string; text: string };

const card = (r: ResourceCard | null | undefined) =>
  r ? `${RESOURCE_INFO[r].icon} ${RESOURCE_INFO[r].label}` : "a card";

function tileName(gameState: GameState, coordinate: number[]): string {
  try {
    const { tile } = findTileByCoordinate(gameState, coordinate);
    if (tile.type === "RESOURCE_TILE") {
      return `the ${tile.number} ${RESOURCE_INFO[tile.resource].icon}`;
    }
    if (tile.type === "DESERT") return "the desert";
  } catch {
    // fall through
  }
  return "a tile";
}

/** A sentence for one entry of the game log, e.g. "Blue rolled 8". */
export function describeActionRecord(
  gameState: GameState,
  record: GameActionRecord,
): LogEntry {
  const [action, result] = record as [any, any];
  const color: Color = action[0];
  const you = getHumanColor(gameState) === color;
  const who = you ? "You" : colorName(color);
  const value = action[2];

  const text = (() => {
    switch (action[1]) {
      case "ROLL": {
        const [a, b] = result as [number, number];
        return `rolled ${a + b}`;
      }
      case "DISCARD_RESOURCE":
        return `discarded ${card(result ?? value)}`;
      case "BUY_DEVELOPMENT_CARD":
        return "bought a development card";
      case "BUILD_SETTLEMENT": {
        // A starting settlement that pays out lists the cards it brought in.
        if (!Array.isArray(result)) return "built a settlement";
        if (result.length === 0) return "built a settlement, but it borders no resources to collect";
        const counts: Partial<Record<ResourceCard, number>> = {};
        (result as ResourceCard[]).forEach((r) => (counts[r] = (counts[r] ?? 0) + 1));
        return `built a settlement and collected ${describeCounts(counts)}`;
      }
      case "BUILD_CITY":
        return "built a city";
      case "BUILD_ROAD":
        return "built a road";
      case "PLAY_KNIGHT_CARD":
        return "played a Knight";
      case "PLAY_ROAD_BUILDING":
        return "played Road Building";
      case "PLAY_MONOPOLY":
        return `played Monopoly on ${card(value)}`;
      case "PLAY_YEAR_OF_PLENTY":
        return `took ${(value as ResourceCard[]).map(card).join(" + ")} (Year of Plenty)`;
      case "MOVE_ROBBER": {
        const [coordinate, victim] = value as [number[], Color | null];
        const where = tileName(gameState, coordinate);
        if (!victim) return `moved the robber to ${where}`;
        const victimName =
          getHumanColor(gameState) === victim ? "you" : colorName(victim);
        const stolen = result ? ` (${card(result)})` : "";
        return `moved the robber to ${where} and stole from ${victimName}${stolen}`;
      }
      case "MARITIME_TRADE": {
        const given = (value as (ResourceCard | null)[])
          .slice(0, 4)
          .filter(Boolean) as ResourceCard[];
        return `traded ${given.length} ${RESOURCE_INFO[given[0]].icon} for 1 ${RESOURCE_INFO[value[4] as ResourceCard].icon} with the bank`;
      }
      case "OFFER_TRADE":
        return `offered ${describeCounts(freqdeckToCounts(value.slice(0, 5)))} for ${describeCounts(freqdeckToCounts(value.slice(5, 10)))}`;
      case "ACCEPT_TRADE":
        return "accepted the offer";
      case "REJECT_TRADE":
        return "declined the offer";
      case "CONFIRM_TRADE": {
        const partner = value[10] as Color;
        return `traded ${describeCounts(freqdeckToCounts(value.slice(0, 5)))} for ${describeCounts(freqdeckToCounts(value.slice(5, 10)))} with ${getHumanColor(gameState) === partner ? "you" : colorName(partner)}`;
      }
      case "CANCEL_TRADE":
        return "called off the trade";
      case "END_TURN":
        return "ended the turn";
      default:
        return String(action[1]).toLowerCase().replaceAll("_", " ");
    }
  })();

  return { color, who, text };
}

export function describeLatest(gameState: GameState): string | null {
  const last = gameState.action_records[gameState.action_records.length - 1];
  if (!last) return null;
  const { who, text } = describeActionRecord(gameState, last);
  return `${who} ${text}`;
}

export type LogLine = LogEntry & { index: number; type: string };

/**
 * The game log, oldest first. A trade offer and the replies to it read as
 * one line ("Orange offered 1 🧱 for 1 🌾 · no takers"), not one line per
 * seat: the replies are the noisiest part of a game.
 */
export function buildLog(gameState: GameState): LogLine[] {
  const records = gameState.action_records;
  const lines: LogLine[] = [];
  const name = (c: Color) => (getHumanColor(gameState) === c ? "you" : colorName(c));
  for (let i = 0; i < records.length; i++) {
    const type = records[i][0][1] as string;
    const entry = describeActionRecord(gameState, records[i]);
    if (type !== "OFFER_TRADE") {
      lines.push({ ...entry, index: i, type });
      continue;
    }
    const takers: Color[] = [];
    let j = i + 1;
    for (; j < records.length; j++) {
      const t = records[j][0][1];
      if (t === "ACCEPT_TRADE") takers.push(records[j][0][0]);
      else if (t !== "REJECT_TRADE") break;
    }
    const closed = j < records.length;
    const cancelled = closed && records[j][0][1] === "CANCEL_TRADE";
    let suffix = "";
    if (takers.length) suffix = ` · ${takers.map(name).join(" and ")} accepted`;
    else if (closed) suffix = " · no takers";
    lines.push({ ...entry, text: entry.text + suffix, index: i, type });
    // A call-off after nobody accepted says nothing new.
    i = cancelled && !takers.length ? j : j - 1;
  }
  return lines;
}
