import { useEffect, useRef, useState, useContext } from "react";
import { useParams } from "react-router-dom";
import { GridLoader } from "react-spinners";
import { useSnackbar } from "notistack";

import ZoomableBoard from "./ZoomableBoard";
import ActionsToolbar from "./ActionsToolbar";

import "./GameScreen.scss";
import LeftDrawer from "../components/LeftDrawer";
import RightDrawer from "../components/RightDrawer";
import { store } from "../store";
import ACTIONS from "../actions";
import {
  type StateIndex,
  getState,
  postAction,
  setPerspective,
} from "../utils/apiClient";
import { dispatchSnackbar } from "../components/Snackbar";
import { getHumanColor } from "../utils/stateUtils";
import type { GameState } from "../utils/api.types";
import { cueFor, play } from "../utils/sound";
import AnalysisBox from "../components/AnalysisBox";
import TableInfo from "../components/TableInfo";
import { Alert, Divider } from "@mui/material";
import GameHeader from "../components/GameHeader";
import ScoreStrip from "../components/ScoreStrip";

/**
 * How long a bot's move stays on screen before the next one, by what it
 * was: long enough to see dice land and a piece go down, while replies to
 * an offer and the end of a turn pass quickly.
 */
const PACE_MS: Record<string, number> = {
  ROLL: 900,
  BUILD_SETTLEMENT: 750,
  BUILD_CITY: 750,
  BUILD_ROAD: 550,
  MOVE_ROBBER: 900,
  PLAY_KNIGHT_CARD: 700,
  PLAY_MONOPOLY: 900,
  PLAY_YEAR_OF_PLENTY: 800,
  PLAY_ROAD_BUILDING: 700,
  BUY_DEVELOPMENT_CARD: 600,
  MARITIME_TRADE: 600,
  OFFER_TRADE: 800,
  CONFIRM_TRADE: 700,
  ACCEPT_TRADE: 200,
  REJECT_TRADE: 150,
  CANCEL_TRADE: 200,
  DISCARD_RESOURCE: 250,
  END_TURN: 350,
};
const DEFAULT_PACE_MS = 400;

function paceFor(gameState: GameState): number {
  const last = gameState.action_records[gameState.action_records.length - 1];
  return (last && PACE_MS[last[0][1]]) ?? DEFAULT_PACE_MS;
}

function GameScreen({ replayMode }: { replayMode: boolean }) {
  const { gameId, stateIndex } = useParams();
  const { state, dispatch } = useContext(store);
  const { enqueueSnackbar, closeSnackbar } = useSnackbar();
  const [isBotThinking, setIsBotThinking] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const prevGameIdRef = useRef<string | undefined>(gameId);

  // Load game state
  useEffect(() => {
    if (!gameId) {
      return;
    }

    let cancelled = false;
    setLoadError(null);
    if (
      prevGameIdRef.current !== gameId ||
      (state.gameState && state.gameState.game?.id !== gameId)
    ) {
      prevGameIdRef.current = gameId;
      dispatch({ type: ACTIONS.SET_GAME_STATE, data: null });
    }

    // Every request carries the perspective, so set it before fetching and
    // refetch whenever it changes.
    setPerspective(state.perspective);
    (async () => {
      try {
        const gameState = await getState(gameId, stateIndex as StateIndex);
        if (!cancelled) {
          dispatch({ type: ACTIONS.SET_GAME_STATE, data: gameState });
        }
      } catch (err: any) {
        if (!cancelled) {
          setLoadError(
            err?.response?.data?.description ||
              err?.message ||
              "Failed to load game state."
          );
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [gameId, stateIndex, state.perspective, dispatch]);

  // Sounds for what just happened, and the tab title says when it's you.
  const previous = useRef<GameState | null>(null);
  useEffect(() => {
    const next = state.gameState;
    if (!next) return;
    const human = getHumanColor(next);
    if (!replayMode) {
      const cue = cueFor(previous.current, next, human);
      if (cue) play(cue);
    }
    previous.current = next;
    const yourMove =
      !replayMode && !next.winning_color && !!human && next.current_color === human;
    document.title = yourMove ? "● Your turn · Catanatron" : "Catanatron";
  }, [state.gameState, replayMode]);
  useEffect(() => () => void (document.title = "Catanatron"), []);

  // Maybe kick off next query?
  // Key on game id + state_index rather than the gameState object reference so
  // refetching the same state on a perspective toggle doesn't cancel and double-POST.
  const currentGameState = state.gameState;
  const loadedGameId = currentGameState?.game?.id;
  const loadedStateIndex = currentGameState?.state_index;
  const isBotTurn = Boolean(
    currentGameState &&
      loadedGameId === gameId &&
      currentGameState.bot_colors.includes(currentGameState.current_color) &&
      !currentGameState.winning_color
  );
  useEffect(() => {
    if (!currentGameState || replayMode || !gameId || !isBotTurn) {
      return;
    }
    let cancelled = false;
    let timeoutId: ReturnType<typeof setTimeout> | undefined;

    // Make bot click next action, once the one on screen has been seen.
    const pace = paceFor(currentGameState);
    (async () => {
      setIsBotThinking(true);
      const start = Date.now();
      try {
        const gameState = await postAction(gameId);
        if (cancelled) {
          return;
        }
        const requestTime = Date.now() - start;
        timeoutId = setTimeout(() => {
          if (cancelled) {
            return;
          }
          // simulate thinking
          setIsBotThinking(false);
          dispatch({ type: ACTIONS.SET_GAME_STATE, data: gameState });
          if (getHumanColor(gameState)) {
            dispatchSnackbar(enqueueSnackbar, closeSnackbar, gameState);
          }
        }, Math.max(0, pace - requestTime));
      } catch (err: any) {
        if (!cancelled) {
          setIsBotThinking(false);
          enqueueSnackbar(
            err?.response?.data?.description ||
              err?.message ||
              "Failed to advance bot turn.",
            { variant: "error" }
          );
        }
      }
    })();

    return () => {
      cancelled = true;
      setIsBotThinking(false);
      if (timeoutId !== undefined) {
        clearTimeout(timeoutId);
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    gameId,
    replayMode,
    loadedGameId,
    loadedStateIndex,
    isBotTurn,
    dispatch,
    enqueueSnackbar,
    closeSnackbar,
  ]);

  if (loadError) {
    return (
      <main>
        <Alert severity="error">{loadError}</Alert>
      </main>
    );
  }

  if (!state.gameState) {
    return (
      <main>
        <GridLoader
          className="loader"
          color="#fff8ec"
          size={100}
        />
      </main>
    );
  }

  return (
    <main>
      <GameHeader confirmLeave={!replayMode && !state.gameState.winning_color} />
      <ScoreStrip gameState={state.gameState} />
      <ZoomableBoard replayMode={replayMode} />
      <ActionsToolbar isBotThinking={isBotThinking} replayMode={replayMode} />
      <LeftDrawer />
      <RightDrawer>
        <TableInfo gameState={state.gameState} />
        <AnalysisBox stateIndex={(stateIndex as StateIndex) ?? "latest"} />
        <Divider />
      </RightDrawer>
    </main>
  );
}

export default GameScreen;
