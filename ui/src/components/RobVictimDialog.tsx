import { Button, Dialog, DialogActions, DialogContent, DialogTitle } from "@mui/material";

import type { Color, GameAction, GameState, MoveRobberAction } from "../utils/api.types";
import { PLAYER_COLOR_HEX, RESOURCE_ORDER, colorName } from "../utils/resources";
import { playerKey } from "../utils/stateUtils";

import "./RobVictimDialog.scss";

/**
 * Shown after placing the robber on a tile that touches more than one
 * player: pick whom to steal a card from.
 */
export default function RobVictimDialog({
  choices,
  gameState,
  onChoose,
  onCancel,
}: {
  /** MOVE_ROBBER actions for one tile, one per possible victim. */
  choices: GameAction[] | null;
  gameState: GameState;
  onChoose: (action: GameAction) => void;
  onCancel: () => void;
}) {
  return (
    <Dialog
      open={!!choices}
      onClose={onCancel}
      className="rob-victim-dialog"
      maxWidth="xs"
      fullWidth
    >
      <DialogTitle>Who do you rob?</DialogTitle>
      <DialogContent>
        <div className="victims">
          {(choices ?? []).map((action) => {
            const victim = (action as MoveRobberAction)[2][1] as Color;
            const key = playerKey(gameState, victim);
            // Hidden hands come as a total; visible ones card by card.
            const cards =
              gameState.player_state[`${key}_NUM_RESOURCES_IN_HAND`] ??
              RESOURCE_ORDER.reduce(
                (n, r) => n + (gameState.player_state[`${key}_${r}_IN_HAND`] ?? 0),
                0,
              );
            const vps = gameState.player_state[`${key}_VICTORY_POINTS`] ?? 0;
            const seat = gameState.seats?.find((s) => s.color === victim);
            return (
              <button
                key={victim}
                type="button"
                className="victim"
                style={{ "--player-color": PLAYER_COLOR_HEX[victim] } as React.CSSProperties}
                onClick={() => onChoose(action)}
                aria-label={`Rob ${colorName(victim)}`}
              >
                <span className="swatch" />
                <span className="who">
                  {colorName(victim)}
                  {seat?.is_bot && <small> · {seat.name}</small>}
                </span>
                <span className="cards" title={`${cards} resource card(s) in hand`}>
                  {cards} {cards === 1 ? "card" : "cards"}
                </span>
                <span className="vps" title="Victory Points">
                  {vps}
                  <small>VP</small>
                </span>
              </button>
            );
          })}
        </div>
      </DialogContent>
      <DialogActions>
        <Button onClick={onCancel}>Pick another tile</Button>
      </DialogActions>
    </Dialog>
  );
}
