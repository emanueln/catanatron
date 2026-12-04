import { useCallback, useContext } from "react";
import cn from "classnames";
import SwipeableDrawer from "@mui/material/SwipeableDrawer";
import Drawer from "@mui/material/Drawer";

import Button from "@mui/material/Button";

import Hidden from "./Hidden";
import PlayerStateBox from "./PlayerStateBox";
import { describeActionRecord } from "../utils/describeAction";
import { PLAYER_COLOR_HEX } from "../utils/resources";
import { piecesLeft, vpBreakdown } from "../utils/tableInfo";
import { store } from "../store";
import ACTIONS from "../actions";
import { getHumanColor, playerKey } from "../utils/stateUtils";
import { type GameState } from "../utils/api.types";
import { isTabOrShift, type InteractionEvent } from "../utils/events";

import "./LeftDrawer.scss";

function PerspectiveToggle({ gameState }: { gameState: GameState }) {
  const { state, dispatch } = useContext(store);
  const humanColor = getHumanColor(gameState);
  if (!humanColor || gameState.winning_color) {
    // Bots only, there is no seat to sit in; or the game is over and every
    // hand is face up anyway.
    return null;
  }
  const seated = state.perspective !== null;
  return (
    <Button
      className="perspective-toggle"
      size="small"
      onClick={() =>
        dispatch({
          type: ACTIONS.SET_PERSPECTIVE,
          data: seated ? null : "HUMAN",
        })
      }
      title={
        seated
          ? "Bots' cards, development cards included, are hidden. Click to peek at every hand."
          : "Every hand is face up. Click to hide the bots' cards again."
      }
    >
      {seated ? "🙈 Bot hands hidden" : "👁 All hands visible"}
    </Button>
  );
}

function DrawerContent({ gameState }: { gameState: GameState }) {
  const { state } = useContext(store);
  const humanColor = getHumanColor(gameState);
  const playerSections = gameState.colors.map((color) => {
    const key = playerKey(gameState, color);
    return (
      <PlayerStateBox
        key={color}
        playerState={gameState.player_state}
        playerKey={key}
        color={color}
        isYou={color === humanColor}
        isCurrent={color === gameState.current_color && !gameState.winning_color}
        seatName={gameState.seats?.find((seat) => seat.color === color)?.name}
        vps={vpBreakdown(gameState, color)}
        pieces={piecesLeft(gameState, color)}
        gain={color === humanColor ? undefined : state.lastGains?.byColor[color]}
        rollIndex={state.lastGains?.stateIndex}
      />
    );
  });

  return (
    <>
      <div className="drawer-title">
        <span>Players</span>
        <PerspectiveToggle gameState={gameState} />
      </div>
      {playerSections}
      <div className="drawer-title">
        <span>Game log</span>
      </div>
      <div className="log">
        {gameState.action_records
          .slice()
          .reverse()
          .map((actionRecord, i) => {
            const { color, who, text } = describeActionRecord(
              gameState,
              actionRecord,
            );
            return (
              <div key={i} className={cn("action", actionRecord[0][1].toLowerCase())}>
                <span
                  className="log-dot"
                  style={{ background: PLAYER_COLOR_HEX[color] }}
                />
                <span>
                  <strong>{who}</strong> {text}
                </span>
              </div>
            );
          })}
      </div>
    </>
  );
}

export default function LeftDrawer() {
  const { state, dispatch } = useContext(store);
  const iOS = /iPad|iPhone|iPod/.test(navigator.userAgent);

  const openLeftDrawer = useCallback(
    (event: InteractionEvent) => {
      if (isTabOrShift(event)) {
        return;
      }

      dispatch({ type: ACTIONS.SET_LEFT_DRAWER_OPENED, data: true });
    },
    [dispatch],
  );
  const closeLeftDrawer = useCallback(
    (event: InteractionEvent) => {
      if (isTabOrShift(event)) {
        return;
      }

      dispatch({ type: ACTIONS.SET_LEFT_DRAWER_OPENED, data: false });
    },
    [dispatch],
  );

  return (
    <>
      <Hidden breakpoint={{ size: "md", direction: "up" }} implementation="js">
        <SwipeableDrawer
          className="left-drawer"
          anchor="left"
          open={state.isLeftDrawerOpen}
          onClose={closeLeftDrawer}
          onOpen={openLeftDrawer}
          disableBackdropTransition={!iOS}
          disableDiscovery={iOS}
          onKeyDown={closeLeftDrawer}
        >
          <DrawerContent gameState={state.gameState as GameState} />
        </SwipeableDrawer>
      </Hidden>
      <Hidden
        breakpoint={{ size: "sm", direction: "down" }}
        implementation="css"
      >
        <Drawer className="left-drawer" anchor="left" variant="permanent" open>
          <DrawerContent gameState={state.gameState as GameState} />
        </Drawer>
      </Hidden>
    </>
  );
}
