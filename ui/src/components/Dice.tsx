import type { Color, GameState } from "../utils/api.types";
import { lastRoll } from "../utils/gains";
import { PLAYER_COLOR_HEX, colorName } from "../utils/resources";
import { getHumanColor } from "../utils/stateUtils";

import "./Dice.scss";

// Pip positions on a 3x3 grid, by face value.
const PIPS: Record<number, number[]> = {
  1: [4],
  2: [0, 8],
  3: [0, 4, 8],
  4: [0, 2, 6, 8],
  5: [0, 2, 4, 6, 8],
  6: [0, 2, 3, 5, 6, 8],
};

function Die({ value }: { value: number }) {
  return (
    <span className="die">
      {Array.from({ length: 9 }, (_, i) => (
        <span key={i} className={PIPS[value]?.includes(i) ? "pip" : ""} />
      ))}
    </span>
  );
}

/** The most recent roll, rolling in whenever a new one happens. */
export default function Dice({ gameState }: { gameState: GameState }) {
  const roll = lastRoll(gameState);
  if (!roll) return null;
  const [a, b] = roll.dice;
  const who: Color = roll.color;
  const label = getHumanColor(gameState) === who ? "You" : colorName(who);
  return (
    <div
      className="dice"
      key={roll.index}
      title={`${label} rolled ${a + b}`}
      style={{ "--roller": PLAYER_COLOR_HEX[who] } as React.CSSProperties}
    >
      <Die value={a} />
      <Die value={b} />
      <span className={a + b === 7 ? "sum robber" : "sum"}>{a + b}</span>
    </div>
  );
}
