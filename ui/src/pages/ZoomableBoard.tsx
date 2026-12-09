import { useCallback, useContext, useEffect, useRef, useState } from "react";
import { TransformWrapper, TransformComponent } from "react-zoom-pan-pinch";
import { useMediaQuery, useTheme } from "@mui/material";
import { useSnackbar } from "notistack";

import useWindowSize from "../utils/useWindowSize";

import "./Board.scss";
import { store } from "../store";
import { isPlayersTurn } from "../utils/stateUtils";
import { postAction } from "../utils/apiClient";
import type { CatanState } from "../store";
import { useParams } from "react-router-dom";
import ACTIONS from "../actions";
import Board from "./Board";
import RobVictimDialog from "../components/RobVictimDialog";
import type { GameAction, TileCoordinate } from "../utils/api.types";

/**
 * Returns object representing actions to be taken if click on node.
 * @returns {3 => ["BLUE", "BUILD_CITY", 3], ...}
 */
function buildNodeActions(state: CatanState) {
  if (!state.gameState)
    throw new Error("GameState is not ready!");

  if (!isPlayersTurn(state.gameState)) {
    return {};
  }

  const nodeActions: Record<number, GameAction> = {};
  const buildInitialSettlementActions = state.gameState.is_initial_build_phase
    ? state.gameState.current_playable_actions.filter(
        (action) => action[1] === "BUILD_SETTLEMENT"
      )
    : [];
  const inInitialBuildPhase = state.gameState.is_initial_build_phase;
  if (inInitialBuildPhase) {
    buildInitialSettlementActions.forEach((action) => {
      nodeActions[action[2]] = action;
    });
  } else if (state.isBuildingSettlement) {
    state.gameState.current_playable_actions
      .filter((action) => action[1] === "BUILD_SETTLEMENT")
      .forEach((action) => {
        nodeActions[action[2]] = action;
      });
  } else if (state.isBuildingCity) {
    state.gameState.current_playable_actions
      .filter((action) => action[1] === "BUILD_CITY")
      .forEach((action) => {
        nodeActions[action[2]] = action;
      });
  }
  return nodeActions;
}

function buildEdgeActions(state: CatanState) {
  if (!state.gameState)
    throw new Error("GameState is not ready!");
  if (!isPlayersTurn(state.gameState)) {
    return {};
  }

  const edgeActions: Record<`${number},${number}`, GameAction> = {};
  const buildInitialRoadActions = state.gameState.is_initial_build_phase
    ? state.gameState.current_playable_actions.filter(
        (action) => action[1] === "BUILD_ROAD"
      )
    : [];
  const inInitialBuildPhase = state.gameState.is_initial_build_phase;
  if (inInitialBuildPhase) {
    buildInitialRoadActions.forEach((action) => {
      edgeActions[`${action[2][0]},${action[2][1]}`] = action;
    });
  } else if (state.isBuildingRoad || state.isRoadBuilding) {
    state.gameState.current_playable_actions
      .filter((action) => action[1] === "BUILD_ROAD")
      .forEach((action) => {
        edgeActions[`${action[2][0]},${action[2][1]}`] = action;
      });
  }
  return edgeActions;
}

type ZoomableBoardProps = {
  replayMode: boolean;
}

export default function ZoomableBoard({ replayMode }: ZoomableBoardProps) {
  const { gameId } = useParams();
  const { state, dispatch } = useContext(store);
  const { width, height } = useWindowSize();
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.up("md"));
  const [show, setShow] = useState(false);
  const [robChoices, setRobChoices] = useState<GameAction[] | null>(null);
  const busyRef = useRef(false);
  const { enqueueSnackbar } = useSnackbar();
  const gameState = state.gameState;

  useEffect(() => {
    setRobChoices(null);
  }, [gameState?.state_index, state.isMovingRobber]);

  const sendAction = useCallback(
    async (action: GameAction) => {
      if (!gameId || busyRef.current) {
        return;
      }
      busyRef.current = true;
      try {
        const nextGameState = await postAction(gameId, action);
        dispatch({ type: ACTIONS.SET_GAME_STATE, data: nextGameState });
      } catch (err: any) {
        enqueueSnackbar(
          err?.response?.data?.description ||
            err?.message ||
            "Action failed.",
          { variant: "error" }
        );
      } finally {
        busyRef.current = false;
      }
    },
    [gameId, dispatch, enqueueSnackbar]
  );

  const buildOnNodeClick = useCallback(
    (_id: number, action?: GameAction) => async () => {
      if (action) {
        await sendAction(action);
      }
    },
    [sendAction]
  );
  const buildOnEdgeClick = useCallback(
    (_id: [number, number], action?: GameAction) => async () => {
      if (action) {
        await sendAction(action);
      }
    },
    [sendAction]
  );
  const handleTileClick = useCallback(
    (coordinate: TileCoordinate) => {
      if (replayMode || !state.isMovingRobber || !gameState) return;
      // One MOVE_ROBBER action per player who could be robbed on this tile
      // (or a single one with no victim).
      const matching = gameState.current_playable_actions.filter(
        (action) =>
          action[1] === "MOVE_ROBBER" &&
          action[2][0].every(
            (val: number, index: number) => val === coordinate[index],
          ),
      );
      if (matching.length > 1) {
        setRobChoices(matching);
      } else if (matching.length === 1) {
        void sendAction(matching[0]);
      }
    },
    [state.isMovingRobber, gameState, sendAction]
  );

  useEffect(() => {
    const timer = setTimeout(() => {
      setShow(true);
    }, 300);
    return () => clearTimeout(timer);
  }, []);

  if (!gameState) {
    throw new Error("GameState is not ready!");
  }
  if (!gameId) {
    throw new Error("expecting gameId in URL");
  }

  const nodeActions = replayMode ? {} : buildNodeActions(state);
  const edgeActions = replayMode ? {} : buildEdgeActions(state);
  const robberCoordinates = new Set(
    !replayMode && state.isMovingRobber
      ? gameState.current_playable_actions
          .filter((action) => action[1] === "MOVE_ROBBER")
          .map((action) => `${action[2][0]}`)
      : []
  );

  if (!width || !height) return null;

  return (
    <TransformWrapper>
      <div className="board-container">
        <TransformComponent>
          <Board
            width={width}
            height={height}
            buildOnNodeClick={buildOnNodeClick}
            buildOnEdgeClick={buildOnEdgeClick}
            handleTileClick={handleTileClick}
            nodeActions={nodeActions}
            edgeActions={edgeActions}
            replayMode={replayMode}
            show={show}
            gameState={gameState}
            isMobile={isMobile}
            isMovingRobber={state.isMovingRobber}
            robberCoordinates={robberCoordinates}
          />
        </TransformComponent>
      </div>
      <RobVictimDialog
        choices={robChoices}
        gameState={gameState}
        onCancel={() => setRobChoices(null)}
        onChoose={(action) => {
          setRobChoices(null);
          void sendAction(action);
        }}
      />
    </TransformWrapper>
  );
}
