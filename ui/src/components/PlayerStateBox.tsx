import cn from "classnames";

import "./PlayerStateBox.scss";
import { type Color, type PlayerState } from "../utils/api.types";
import { PLAYER_COLOR_HEX, colorName } from "../utils/resources";
import ResourceCards from "./ResourceCards";
import GainsBubble from "./GainsBubble";
import type { PlayerGain } from "../utils/gains";
import type { VpBreakdown } from "../utils/tableInfo";
import { describeVps } from "../utils/tableInfo";

export default function PlayerStateBox({
  playerState,
  playerKey,
  color,
  isYou = false,
  isCurrent = false,
  seatName,
  vps,
  pieces,
  gain,
  rollIndex,
}: {
  playerState: PlayerState;
  playerKey: string;
  color: Color;
  isYou?: boolean;
  isCurrent?: boolean;
  /** e.g. "Catanatron", "AlphaBeta" */
  seatName?: string;
  vps?: VpBreakdown;
  pieces?: { roads: number; settlements: number; cities: number };
  gain?: PlayerGain;
  rollIndex?: number;
}) {
  // Seen from another seat, the score with hidden victory-point cards in it
  // is not published; fall back to the public one.
  const actualVps =
    playerState[`${playerKey}_ACTUAL_VICTORY_POINTS`] ??
    playerState[`${playerKey}_VICTORY_POINTS`];
  const hasArmy = playerState[`${playerKey}_HAS_ARMY`];
  const hasRoad = playerState[`${playerKey}_HAS_ROAD`];
  return (
    <div
      className={cn("player-state-box", color, { current: isCurrent })}
      style={{ "--player-color": PLAYER_COLOR_HEX[color] } as React.CSSProperties}
    >
      <div className="player-header">
        <span className="player-swatch" />
        <span className="player-name">
          {isYou ? "You" : colorName(color)}
          {!isYou && <small> · {seatName ?? "bot"}</small>}
        </span>
        {isCurrent && <span className="turn-badge">turn</span>}
        <span
          className="vp-badge"
          title={vps ? `Victory Points: ${describeVps(vps)}` : "Victory Points"}
        >
          {actualVps}
          <small>VP</small>
        </span>
      </div>
      <GainsBubble className="card-gains" gain={gain} rollIndex={rollIndex} />
      <ResourceCards playerState={playerState} playerKey={playerKey} compact />
      <div className="scores">
        <span className={cn("stat", { earned: hasArmy })} title="Knights played (Largest Army)">
          ⚔️ {playerState[`${playerKey}_PLAYED_KNIGHT`]}
          {hasArmy && <em>Largest Army</em>}
        </span>
        <span className={cn("stat", { earned: hasRoad })} title="Longest road (Longest Road)">
          🛤️ {playerState[`${playerKey}_LONGEST_ROAD_LENGTH`]}
          {hasRoad && <em>Longest Road</em>}
        </span>
        {pieces && (
          <span
            className="pieces"
            title={`Pieces left: ${pieces.settlements} settlements, ${pieces.cities} cities, ${pieces.roads} roads`}
          >
            🏠{pieces.settlements} 🏰{pieces.cities} ▬{pieces.roads}
          </span>
        )}
      </div>
    </div>
  );
}
