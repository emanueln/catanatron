import { getHumanColor, isPlayersTurn } from "../utils/stateUtils";
import { type GameState } from "../utils/api.types";
import { PLAYER_COLOR_HEX, colorName } from "../utils/resources";

import "./Prompt.scss";

function humanizePrompt(currentPrompt: string): string {
  switch (currentPrompt) {
    case "ROLL":
    case "PLAY_TURN":
      return "Your turn";
    case "BUILD_INITIAL_SETTLEMENT":
      return "Place a settlement";
    case "BUILD_INITIAL_ROAD":
      return "Place a road";
    default:
      return currentPrompt.replaceAll("_", " ").toLowerCase();
  }
}

export default function Prompt({
  gameState,
  isBotThinking,
}: {
  gameState: GameState;
  isBotThinking: boolean;
}) {
  const human = getHumanColor(gameState);
  const current = gameState.current_color;
  let prompt = "";
  if (gameState.winning_color) {
    prompt =
      gameState.winning_color === human
        ? "🏆 You win!"
        : `🏆 ${colorName(gameState.winning_color)} wins`;
  } else if (gameState.current_prompt === "DECIDE_TRADE") {
    const offerer = gameState.colors[gameState.current_trade?.[10]];
    prompt =
      offerer === human
        ? "The bots are considering your offer…"
        : `${colorName(current)} is considering ${colorName(offerer)}'s offer…`;
  } else if (gameState.current_prompt === "DECIDE_ACCEPTEES") {
    prompt = `${colorName(current)} is choosing a trade partner…`;
  } else if (isPlayersTurn(gameState)) {
    prompt = humanizePrompt(gameState.current_prompt);
  } else {
    prompt = `${colorName(current)} is playing${isBotThinking ? "…" : ""}`;
  }
  return (
    <div className="prompt">
      {!gameState.winning_color && (
        <span className="prompt-dot" style={{ background: PLAYER_COLOR_HEX[current] }} />
      )}
      {prompt}
    </div>
  );
}
