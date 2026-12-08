import { useContext } from "react";
import cn from "classnames";

import ACTIONS from "../actions";
import { store } from "../store";
import type { GameState } from "../utils/api.types";
import { PLAYER_COLOR_HEX, RESOURCE_ORDER, colorName } from "../utils/resources";
import { getHumanColor, playerKey } from "../utils/stateUtils";
import { vpBreakdown } from "../utils/tableInfo";

import "./ScoreStrip.scss";

/**
 * Phones only (the players drawer is off-screen there): everyone's points
 * and hand size at a glance, whose turn it is, and a tap opens the drawer.
 */
export default function ScoreStrip({ gameState }: { gameState: GameState }) {
  const { dispatch } = useContext(store);
  const human = getHumanColor(gameState);
  const open = () => dispatch({ type: ACTIONS.SET_LEFT_DRAWER_OPENED, data: true });
  return (
    <button type="button" className="score-strip" onClick={open} aria-label="Show players">
      {gameState.colors.map((color) => {
        const key = playerKey(gameState, color);
        const ps = gameState.player_state;
        const cards =
          ps[`${key}_NUM_RESOURCES_IN_HAND`] ??
          RESOURCE_ORDER.reduce((n, r) => n + (ps[`${key}_${r}_IN_HAND`] ?? 0), 0);
        const current = color === gameState.current_color && !gameState.winning_color;
        return (
          <span
            key={color}
            className={cn("score", { current, you: color === human })}
            title={`${color === human ? "You" : colorName(color)}: ${vpBreakdown(gameState, color).total} points, ${cards} cards`}
          >
            <span className="swatch" style={{ background: PLAYER_COLOR_HEX[color] }} />
            {color === human && <span className="who">You</span>}
            <b className="vp">{vpBreakdown(gameState, color).total}</b>
            <span className="cards">🂠{cards}</span>
          </span>
        );
      })}
    </button>
  );
}
