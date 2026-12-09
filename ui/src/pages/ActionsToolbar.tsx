import cn from "classnames";
import React, {
  useState,
  useRef,
  useEffect,
  useContext,
  useCallback,
} from "react";
import { Button } from "@mui/material";
import ChevronLeftIcon from "@mui/icons-material/ChevronLeft";
import ChevronRightIcon from "@mui/icons-material/ChevronRight";
import SwapHorizIcon from "@mui/icons-material/SwapHoriz";
import HomeWorkIcon from "@mui/icons-material/HomeWork";
import CasinoIcon from "@mui/icons-material/Casino";
import NavigateNextIcon from "@mui/icons-material/NavigateNext";
import ReplayIcon from "@mui/icons-material/Replay";
import EmojiEventsIcon from "@mui/icons-material/EmojiEvents";
import CloseIcon from "@mui/icons-material/Close";
import MenuItem from "@mui/material/MenuItem";
import ClickAwayListener from "@mui/material/ClickAwayListener";
import Grow from "@mui/material/Grow";
import Paper from "@mui/material/Paper";
import Popper from "@mui/material/Popper";
import MenuList from "@mui/material/MenuList";
import StyleIcon from "@mui/icons-material/Style";
import { Link, useParams } from "react-router-dom";

import Hidden from "../components/Hidden";
import Prompt from "../components/Prompt";
import ResourceCards from "../components/ResourceCards";
import ResourceSelector from "../components/ResourceSelector";
import DiscardPlannerDialog from "../components/DiscardPlannerDialog";
import TradeDialog from "../components/TradeDialog";
import Dice from "../components/Dice";
import GainsBubble from "../components/GainsBubble";
import GameSummaryDialog from "../components/GameSummaryDialog";
import { store, type CatanState } from "../store";
import ACTIONS from "../actions";
import type {
  Color,
  ConfirmTradeAction,
  GameAction,
  GameState,
  ResourceCard,
} from "../utils/api.types";
import { getHumanColor, playerKey } from "../utils/stateUtils";
import { postAction } from "../utils/apiClient";
import {
  BUILD_COSTS,
  colorName,
  costIcons,
  describeCounts,
  freqdeckToCounts,
  PLAYER_COLOR_HEX,
} from "../utils/resources";
import { useDiscardBatchSubmission } from "../hooks/useDiscardBatchSubmission";

import "./ActionsToolbar.scss";
import { useSnackbar } from "notistack";
import { dispatchSnackbar } from "../components/Snackbar";

/** What the board is waiting for you to click, if anything. */
export function boardHint(state: CatanState, human: Color | null): string | null {
  const gs = state.gameState;
  if (!gs || !human || gs.winning_color || gs.current_color !== human) return null;
  if (gs.current_prompt === "BUILD_INITIAL_SETTLEMENT") {
    const left = gs.player_state[`${playerKey(gs, human)}_SETTLEMENTS_AVAILABLE`];
    return `Place your ${left === 5 ? "first" : "second"} settlement on a highlighted spot`;
  }
  if (gs.current_prompt === "BUILD_INITIAL_ROAD") return "Place a road next to it";
  if (state.isMovingRobber) return "Click a tile to move the robber";
  if (state.isRoadBuilding) {
    const roadsLeft = gs.player_state[`${playerKey(gs, human)}_ROADS_AVAILABLE`] ?? state.freeRoadsAvailable;
    const n = Math.min(state.freeRoadsAvailable, roadsLeft);
    return `Place ${n} free road${n === 1 ? "" : "s"} on highlighted edges`;
  }
  const esc = " · Esc to cancel";
  if (state.isBuildingRoad) return "Click a highlighted edge for your road" + esc;
  if (state.isBuildingSettlement) return "Click a highlighted spot for your settlement" + esc;
  if (state.isBuildingCity) return "Click one of your settlements to make it a city" + esc;
  return null;
}

const RESOURCE_ORDER: ResourceCard[] = [
  "WOOD",
  "BRICK",
  "SHEEP",
  "WHEAT",
  "ORE",
];

function PlayButtons() {
  const { gameId } = useParams();
  const { state, dispatch } = useContext(store);
  const { enqueueSnackbar, closeSnackbar } = useSnackbar();
  const [resourceSelectorOpen, setResourceSelectorOpen] = useState(false);
  const [discardPlannerOpen, setDiscardPlannerOpen] = useState(false);
  const [tradeOpen, setTradeOpen] = useState(false);
  const actionBusyRef = useRef(false);
  const { isSubmitting, submitDiscardBatch } = useDiscardBatchSubmission();

  const {
    gameState,
    isPlayingMonopoly,
    isPlayingYearOfPlenty,
    isRoadBuilding,
  } = state;
  // Picked a road, settlement or city but changed your mind.
  const isBuilding =
    state.isBuildingRoad || state.isBuildingSettlement || state.isBuildingCity;
  const cancelBuild = useCallback(() => {
    dispatch({ type: ACTIONS.CANCEL_BUILD });
  }, [dispatch]);
  useEffect(() => {
    if (!isBuilding) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") cancelBuild();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isBuilding, cancelBuild]);

  const key = gameState ? playerKey(gameState, gameState.current_color) : "";
  const humanColor = gameState ? getHumanColor(gameState) : ("RED" as const);
  const discardActionType =
    gameState?.current_playable_actions.find(
      (action) => action[1] === "DISCARD_RESOURCE",
    )?.[1] ?? "DISCARD_RESOURCE";

  const carryOutAction = useCallback(
    (action?: GameAction) => async () => {
      if (!gameId || actionBusyRef.current) {
        return;
      }
      actionBusyRef.current = true;
      try {
        const nextGameState = await postAction(gameId, action);
        dispatch({ type: ACTIONS.SET_GAME_STATE, data: nextGameState });
        dispatchSnackbar(enqueueSnackbar, closeSnackbar, nextGameState);
      } catch (err: any) {
        enqueueSnackbar(
          err?.response?.data?.description ||
            err?.message ||
            "Action failed.",
          { variant: "error" },
        );
      } finally {
        actionBusyRef.current = false;
      }
    },
    [gameId, dispatch, enqueueSnackbar, closeSnackbar],
  );
  const setIsPlayingMonopoly = useCallback(() => {
    dispatch({ type: ACTIONS.SET_IS_PLAYING_MONOPOLY });
    setResourceSelectorOpen(true);
  }, [dispatch]);
  const getDiscardResourceCounts = useCallback(() => {
    if (!gameState) {
      return {} as Partial<Record<ResourceCard, number>>;
    }
    return RESOURCE_ORDER.reduce(
      (counts, resource) => {
        const inHand = gameState.player_state[`${key}_${resource}_IN_HAND`];
        if (inHand > 0) {
          counts[resource] = inHand;
        }
        return counts;
      },
      {} as Partial<Record<ResourceCard, number>>,
    );
  }, [gameState, key]);
  const getValidYearOfPlentyOptions = useCallback(() => {
    if (!gameState) {
      return [];
    }
    return gameState.current_playable_actions
      .filter((action) => action[1] === "PLAY_YEAR_OF_PLENTY")
      .map((action) => action[2]);
  }, [gameState]);
  const handleResourceSelection = useCallback(
    async (selectedResources: ResourceCard | ResourceCard[]) => {
      if (!gameId) {
        return;
      }
      setResourceSelectorOpen(false);
      let nextGameState;
      let action: GameAction;
      try {
        if (isPlayingMonopoly) {
          action = [
            humanColor,
            "PLAY_MONOPOLY",
            selectedResources as ResourceCard,
          ];
          nextGameState = await postAction(gameId, action);
        } else if (isPlayingYearOfPlenty) {
          action = [
            humanColor,
            "PLAY_YEAR_OF_PLENTY",
            selectedResources as [ResourceCard] | [ResourceCard, ResourceCard],
          ];
          nextGameState = await postAction(gameId, action);
        } else {
          console.error("Invalid resource selector mode");
          return;
        }
        dispatch({ type: ACTIONS.SET_GAME_STATE, data: nextGameState });
        dispatchSnackbar(enqueueSnackbar, closeSnackbar, nextGameState);
      } catch (err: any) {
        enqueueSnackbar(
          err?.response?.data?.description ||
            err?.message ||
            "Failed to play development card.",
          { variant: "error" },
        );
      }
    },
    [
      gameId,
      humanColor,
      dispatch,
      enqueueSnackbar,
      closeSnackbar,
      isPlayingMonopoly,
      isPlayingYearOfPlenty,
    ],
  );
  const handleOpenResourceSelector = useCallback(() => {
    setResourceSelectorOpen(true);
  }, []);
  const handleOpenDiscardPlanner = useCallback(() => {
    setDiscardPlannerOpen(true);
  }, []);
  const handleDiscardSelection = useCallback(
    async (resources: ResourceCard[]) => {
      if (!gameId) {
        return;
      }
      setDiscardPlannerOpen(false);
      let lastCommittedState: GameState | null = null;
      try {
        const nextGameState = await submitDiscardBatch({
          discardActionType,
          gameId,
          humanColor,
          resources,
          onProgress: (partialState) => {
            lastCommittedState = partialState;
          },
        });
        dispatch({ type: ACTIONS.SET_GAME_STATE, data: nextGameState });
        dispatchSnackbar(enqueueSnackbar, closeSnackbar, nextGameState);
      } catch (err: any) {
        if (lastCommittedState) {
          dispatch({ type: ACTIONS.SET_GAME_STATE, data: lastCommittedState });
        }
        enqueueSnackbar(
          err?.response?.data?.description ||
            err?.message ||
            "Failed to submit discard.",
          { variant: "error" },
        );
      }
    },
    [
      discardActionType,
      gameId,
      humanColor,
      submitDiscardBatch,
      dispatch,
      enqueueSnackbar,
      closeSnackbar,
    ],
  );
  const setIsPlayingYearOfPlenty = useCallback(() => {
    dispatch({ type: ACTIONS.SET_IS_PLAYING_YEAR_OF_PLENTY });
    setResourceSelectorOpen(true);
  }, [dispatch]);
  const playRoadBuilding = useCallback(async () => {
    if (!gameId || actionBusyRef.current) {
      return;
    }
    actionBusyRef.current = true;
    try {
      const action: GameAction = [humanColor, "PLAY_ROAD_BUILDING", null];
      const nextGameState = await postAction(gameId, action);
      dispatch({ type: ACTIONS.PLAY_ROAD_BUILDING });
      dispatch({ type: ACTIONS.SET_GAME_STATE, data: nextGameState });
      dispatchSnackbar(enqueueSnackbar, closeSnackbar, nextGameState);
    } catch (err: any) {
      enqueueSnackbar(
        err?.response?.data?.description ||
          err?.message ||
          "Failed to play Road Building.",
        { variant: "error" },
      );
    } finally {
      actionBusyRef.current = false;
    }
  }, [gameId, dispatch, enqueueSnackbar, closeSnackbar, humanColor]);
  const playKnightCard = useCallback(async () => {
    if (!gameId || actionBusyRef.current) {
      return;
    }
    actionBusyRef.current = true;
    try {
      const action: GameAction = [humanColor, "PLAY_KNIGHT_CARD", null];
      const nextGameState = await postAction(gameId, action);
      dispatch({ type: ACTIONS.SET_GAME_STATE, data: nextGameState });
      dispatchSnackbar(enqueueSnackbar, closeSnackbar, nextGameState);
    } catch (err: any) {
      enqueueSnackbar(
        err?.response?.data?.description ||
          err?.message ||
          "Failed to play Knight card.",
        { variant: "error" },
      );
    } finally {
      actionBusyRef.current = false;
    }
  }, [gameId, dispatch, enqueueSnackbar, closeSnackbar, humanColor]);
  const buyDevCard = useCallback(async () => {
    if (!gameId || actionBusyRef.current) {
      return;
    }
    actionBusyRef.current = true;
    try {
      const action: GameAction = [humanColor, "BUY_DEVELOPMENT_CARD", null];
      const nextGameState = await postAction(gameId, action);
      dispatch({ type: ACTIONS.SET_GAME_STATE, data: nextGameState });
      dispatchSnackbar(enqueueSnackbar, closeSnackbar, nextGameState);
    } catch (err: any) {
      enqueueSnackbar(
        err?.response?.data?.description ||
          err?.message ||
          "Failed to buy development card.",
        { variant: "error" },
      );
    } finally {
      actionBusyRef.current = false;
    }
  }, [gameId, dispatch, enqueueSnackbar, closeSnackbar, humanColor]);
  const setIsBuildingSettlement = useCallback(() => {
    dispatch({ type: ACTIONS.SET_IS_BUILDING_SETTLEMENT });
  }, [dispatch]);
  const setIsBuildingCity = useCallback(() => {
    dispatch({ type: ACTIONS.SET_IS_BUILDING_CITY });
  }, [dispatch]);
  const toggleBuildingRoad = useCallback(() => {
    dispatch({ type: ACTIONS.TOGGLE_BUILDING_ROAD });
  }, [dispatch]);
  const postTradeAction = useCallback(
    async (action: GameAction) => {
      if (!gameId) {
        return;
      }
      try {
        const nextState = await postAction(gameId, action);
        dispatch({ type: ACTIONS.SET_GAME_STATE, data: nextState });
        dispatchSnackbar(enqueueSnackbar, closeSnackbar, nextState);
      } catch (err: any) {
        enqueueSnackbar(
          err?.response?.data?.description ||
            err?.message ||
            "Trade failed.",
          { variant: "error" },
        );
        throw err;
      }
    },
    [gameId, dispatch, enqueueSnackbar, closeSnackbar],
  );
  const setIsMovingRobber = useCallback(() => {
    dispatch({ type: ACTIONS.SET_IS_MOVING_ROBBER });
  }, [dispatch]);

  if (!gameId) {
    console.error("Game ID is not found in URL parameters.");
    return null;
  }
  if (gameState === null) {
    return null;
  }

  const isRoll =
    gameState.current_prompt === "PLAY_TURN" &&
    !gameState.player_state[`${key}_HAS_ROLLED`];
  const isDiscard = gameState.current_prompt === "DISCARD";
  const isMoveRobber = gameState.current_prompt === "MOVE_ROBBER";
  const isPlayingDevCard =
    isPlayingMonopoly || isPlayingYearOfPlenty || isRoadBuilding;
  const playableDevCardTypes = new Set(
    gameState.current_playable_actions
      .filter((action) => action[1].startsWith("PLAY"))
      .map((action) => action[1]),
  );
  const useItems = [
    {
      label: "Monopoly",
      disabled: !playableDevCardTypes.has("PLAY_MONOPOLY"),
      onClick: setIsPlayingMonopoly,
    },
    {
      label: "Year of Plenty",
      disabled: !playableDevCardTypes.has("PLAY_YEAR_OF_PLENTY"),
      onClick: setIsPlayingYearOfPlenty,
    },
    {
      label: "Road Building",
      disabled: !playableDevCardTypes.has("PLAY_ROAD_BUILDING"),
      onClick: playRoadBuilding,
    },
    {
      label: "Knight",
      disabled: !playableDevCardTypes.has("PLAY_KNIGHT_CARD"),
      onClick: playKnightCard,
    },
  ];

  const buildActionTypes = new Set(
    gameState.is_initial_build_phase
      ? []
      : gameState.current_playable_actions
          .filter(
            (action) =>
              action[1].startsWith("BUY") || action[1].startsWith("BUILD"),
          )
          .map((a) => a[1]),
  );
  const costOf = (k: string) =>
    costIcons(BUILD_COSTS.find((b) => b.key === k)!.cost);
  const buildItems = [
    {
      label: "Road",
      detail: costOf("ROAD"),
      disabled: !buildActionTypes.has("BUILD_ROAD"),
      onClick: toggleBuildingRoad,
    },
    {
      label: "Settlement",
      detail: costOf("SETTLEMENT"),
      disabled: !buildActionTypes.has("BUILD_SETTLEMENT"),
      onClick: setIsBuildingSettlement,
    },
    {
      label: "City",
      detail: costOf("CITY"),
      disabled: !buildActionTypes.has("BUILD_CITY"),
      onClick: setIsBuildingCity,
    },
    {
      label: "Development Card",
      detail: costOf("DEVELOPMENT_CARD"),
      disabled: !buildActionTypes.has("BUY_DEVELOPMENT_CARD"),
      onClick: buyDevCard,
    },
  ];

  const hasRolled = !!gameState.player_state[`${key}_HAS_ROLLED`];
  const canTrade =
    gameState.current_prompt === "PLAY_TURN" &&
    hasRolled &&
    !gameState.is_initial_build_phase;
  const rollAction = carryOutAction([humanColor, "ROLL", null]);
  const endTurnAction = carryOutAction([humanColor, "END_TURN", null]);
  return (
    <>
      <OptionsButton
        disabled={buildActionTypes.size === 0 || isPlayingDevCard}
        menuListId="build-menu-list"
        icon={<HomeWorkIcon />}
        items={buildItems}
      >
        Build
      </OptionsButton>
      {isBuilding && (
        <Button
          variant="outlined"
          color="inherit"
          className="cancel-build"
          startIcon={<CloseIcon />}
          onClick={cancelBuild}
          title="Stop placing this build (Esc)"
        >
          Cancel {state.isBuildingRoad ? "road" : state.isBuildingSettlement ? "settlement" : "city"}
        </Button>
      )}
      <OptionsButton
        disabled={playableDevCardTypes.size === 0 || isPlayingDevCard}
        menuListId="use-menu-list"
        icon={<StyleIcon />}
        items={useItems}
      >
        Dev card
      </OptionsButton>
      <Button
        variant="contained"
        color="secondary"
        disabled={!canTrade || isPlayingDevCard}
        startIcon={<SwapHorizIcon />}
        onClick={() => setTradeOpen(true)}
      >
        Trade
      </Button>
      <Button
        disabled={
          gameState.is_initial_build_phase ||
          isRoadBuilding ||
          isSubmitting
        }
        variant="contained"
        color="primary"
        className={cn("main-action", {
          attention: isRoll && !isSubmitting && !gameState.is_initial_build_phase,
        })}
        startIcon={isRoll ? <CasinoIcon /> : <NavigateNextIcon />}
        onClick={
          isDiscard
            ? handleOpenDiscardPlanner
            : isMoveRobber
              ? setIsMovingRobber
              : isPlayingYearOfPlenty || isPlayingMonopoly
                ? handleOpenResourceSelector
                : isRoll
                  ? rollAction
                  : endTurnAction
        }
      >
        {isDiscard
          ? "Discard"
          : isMoveRobber
            ? "Move robber"
            : isPlayingYearOfPlenty || isPlayingMonopoly
              ? "Select"
              : isRoll
                ? "Roll"
                : "End turn"}
      </Button>
      <ResourceSelector
        open={resourceSelectorOpen}
        onClose={() => {
          setResourceSelectorOpen(false);
          dispatch({ type: ACTIONS.CANCEL_MONOPOLY });
          dispatch({ type: ACTIONS.CANCEL_YEAR_OF_PLENTY });
        }}
        options={getValidYearOfPlentyOptions()}
        onSelect={handleResourceSelection}
        mode={isPlayingMonopoly ? "monopoly" : "yearOfPlenty"}
      />
      <TradeDialog
        open={tradeOpen}
        onClose={() => setTradeOpen(false)}
        gameState={gameState}
        humanColor={humanColor}
        onAction={postTradeAction}
      />
      <DiscardPlannerDialog
        open={discardPlannerOpen}
        onClose={() => setDiscardPlannerOpen(false)}
        onConfirm={handleDiscardSelection}
        remainingDiscardCount={gameState.current_discard_count}
        discardResourceCounts={getDiscardResourceCounts()}
        submitting={isSubmitting}
      />
    </>
  );
}

/** A bot has offered a trade around the table; it's our turn to answer. */
function IncomingOffer({ gameState }: { gameState: GameState }) {
  const { gameId } = useParams();
  const { dispatch } = useContext(store);
  const { enqueueSnackbar, closeSnackbar } = useSnackbar();
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const trade = gameState.current_trade;
  const from = gameState.colors[trade[10]];
  const accept = gameState.current_playable_actions.find((a) => a[1] === "ACCEPT_TRADE");
  const reject = gameState.current_playable_actions.find((a) => a[1] === "REJECT_TRADE");
  // Can't take it anyway: show the offer briefly, then pass on our own.
  useEffect(() => {
    if (accept || !reject) return;
    const timer = setTimeout(() => run(reject), 1800);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gameState.state_index]);
  const run = async (action: GameAction | undefined) => {
    if (!gameId || !action || busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    try {
      const nextState = await postAction(gameId, action);
      dispatch({ type: ACTIONS.SET_GAME_STATE, data: nextState });
      dispatchSnackbar(enqueueSnackbar, closeSnackbar, nextState);
    } catch (err: any) {
      enqueueSnackbar(
        err?.response?.data?.description ||
          err?.message ||
          "Failed to respond to trade offer.",
        { variant: "error" },
      );
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };
  return (
    <div className="trade-responses incoming-offer">
      <div className="trade-summary">
        <span>
          <b style={{ color: PLAYER_COLOR_HEX[from] === "#f7f5ee" ? undefined : PLAYER_COLOR_HEX[from] }}>
            {colorName(from)}
          </b>{" "}
          offers <b>{describeCounts(freqdeckToCounts(trade.slice(0, 5)))}</b>
          {" for your "}
          <b>{describeCounts(freqdeckToCounts(trade.slice(5, 10)))}</b>
        </span>
        {!accept && (
          <span className="trade-accepted">You don't have those cards, passing…</span>
        )}
      </div>
      <div className="trade-buttons">
        <Button
          variant="contained"
          color="secondary"
          disabled={busy || !accept}
          onClick={() => run(accept)}
        >
          Accept
        </Button>
        <Button variant="outlined" color="inherit" disabled={busy} onClick={() => run(reject)}>
          Decline
        </Button>
      </div>
    </div>
  );
}

/** Shown to the offering player once the bots have answered. */
function TradeResponses({ gameState }: { gameState: GameState }) {
  const { gameId } = useParams();
  const { dispatch } = useContext(store);
  const { enqueueSnackbar, closeSnackbar } = useSnackbar();
  const [busy, setBusy] = useState(false);
  const trade = gameState.current_trade;
  const confirms = gameState.current_playable_actions.filter(
    (a): a is ConfirmTradeAction => a[1] === "CONFIRM_TRADE",
  );
  const cancel = gameState.current_playable_actions.find(
    (a) => a[1] === "CANCEL_TRADE",
  );
  const run = async (action: GameAction) => {
    if (!gameId) return;
    setBusy(true);
    try {
      const nextState = await postAction(gameId, action);
      dispatch({ type: ACTIONS.SET_GAME_STATE, data: nextState });
      dispatchSnackbar(enqueueSnackbar, closeSnackbar, nextState);
    } catch (err: any) {
      enqueueSnackbar(
        err?.response?.data?.description ||
          err?.message ||
          "Failed to respond to trade offer.",
        { variant: "error" },
      );
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="trade-responses">
      <div className="trade-summary">
        <span>
          Your offer: <b>{describeCounts(freqdeckToCounts(trade.slice(0, 5)))}</b>
          {" for "}
          <b>{describeCounts(freqdeckToCounts(trade.slice(5, 10)))}</b>
        </span>
        <span className="trade-accepted">
          Accepted by {confirms.map((a) => colorName(a[2][10] as Color)).join(", ")}
        </span>
      </div>
      <div className="trade-buttons">
        {confirms.map((a) => {
          const partner = a[2][10] as Color;
          return (
            <Button
              key={partner}
              variant="contained"
              disabled={busy}
              className="partner-btn"
              style={{
                background: PLAYER_COLOR_HEX[partner],
                color: partner === "WHITE" ? "#3a2a1a" : "#fff",
              }}
              onClick={() => run(a)}
            >
              Trade with {colorName(partner)}
            </Button>
          );
        })}
        {cancel && (
          <Button variant="outlined" color="inherit" disabled={busy} onClick={() => run(cancel)}>
            Call off
          </Button>
        )}
      </div>
    </div>
  );
}

export default function ActionsToolbar({
  isBotThinking,
  replayMode,
}: {
  isBotThinking: boolean;
  replayMode: boolean;
}) {
  const { state, dispatch } = useContext(store);
  const { gameState } = state;
  const winner = gameState?.winning_color ?? null;
  const [summaryOpen, setSummaryOpen] = useState(false);
  // Open the results once, when a game we are watching ends.
  const wasOver = useRef<boolean | null>(null);
  useEffect(() => {
    if (wasOver.current === false && winner) setSummaryOpen(true);
    if (wasOver.current === null && winner && !replayMode) setSummaryOpen(true);
    wasOver.current = !!winner;
  }, [winner, replayMode]);
  const openLeftDrawer = useCallback(() => {
    dispatch({
      type: ACTIONS.SET_LEFT_DRAWER_OPENED,
      data: true,
    });
  }, [dispatch]);

  const openRightDrawer = useCallback(() => {
    dispatch({
      type: ACTIONS.SET_RIGHT_DRAWER_OPENED,
      data: true,
    });
  }, [dispatch]);

  if (gameState === null) {
    console.error("No gameState found...");
    return null;
  }

  const botsTurn = gameState.bot_colors.includes(gameState.current_color);
  const humanColor = getHumanColor(gameState);
  const hint = replayMode ? null : boardHint(state, humanColor);
  return (
    <>
      {gameState.winning_color && (
        <GameSummaryDialog
          open={summaryOpen}
          onClose={() => setSummaryOpen(false)}
          gameState={gameState}
        />
      )}
      <div className="state-summary">
        <Hidden breakpoint={{ size: "md", direction: "up" }}>
          <Button className="open-drawer-btn" onClick={openLeftDrawer}>
            <ChevronLeftIcon />
          </Button>
        </Hidden>
        {humanColor && (
          <ResourceCards
            playerState={gameState.player_state}
            playerKey={playerKey(gameState, humanColor)}
          />
        )}
        {hint && <div className="board-hint" role="status">{hint}</div>}
        {humanColor && !hint && (
          <GainsBubble
            className="hand-gains"
            gain={state.lastGains?.byColor[humanColor]}
            rollIndex={state.lastGains?.stateIndex}
          />
        )}
        <Dice gameState={gameState} />
        <Hidden breakpoint={{ size: "lg", direction: "up" }}>
          <Button
            className="open-drawer-btn"
            onClick={openRightDrawer}
          >
            <ChevronRightIcon />
          </Button>
        </Hidden>
      </div>
      <div className="actions-toolbar">
        {!(botsTurn || gameState.winning_color) &&
          !replayMode &&
          (gameState.current_prompt === "DECIDE_ACCEPTEES" ? (
            <TradeResponses gameState={gameState} />
          ) : gameState.current_prompt === "DECIDE_TRADE" ? (
            <IncomingOffer gameState={gameState} />
          ) : (
            <PlayButtons />
          ))}
        {(botsTurn || gameState.winning_color) && (
          <Prompt gameState={gameState} isBotThinking={isBotThinking} />
        )}
        {gameState.winning_color && (
          <Button
            variant="contained"
            color="secondary"
            startIcon={<EmojiEventsIcon />}
            onClick={() => setSummaryOpen(true)}
          >
            Results
          </Button>
        )}
        {gameState.winning_color && !replayMode && (
          <Button
            component={Link}
            to="/"
            variant="contained"
            color="primary"
            className="main-action"
            startIcon={<ReplayIcon />}
          >
            New game
          </Button>
        )}
        {/* <Button
          disabled={disabled}
          className="confirm-btn"
          variant="contained"
          color="primary"
          onClick={onTick}
        >
          Ok
        </Button> */}

        {/* <Button onClick={zoomIn}>Zoom In</Button>
      <Button onClick={zoomOut}>Zoom Out</Button> */}
      </div>
    </>
  );
}

type OptionItem = {
  label: string;
  /** Shown to the right, e.g. a cost. */
  detail?: string;
  disabled: boolean;
  onClick: (event: MouseEvent | TouchEvent) => void;
};

type OptionsButtonProps = {
  menuListId: string;
  icon: any;
  children: React.ReactNode;
  items: OptionItem[];
  disabled: boolean;
};

function OptionsButton({
  menuListId,
  icon,
  children,
  items,
  disabled,
}: OptionsButtonProps) {
  const [open, setOpen] = useState(false);
  const anchorRef = useRef<HTMLAnchorElement>(null);

  const handleToggle = (event: React.MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault();
    setOpen((prevOpen) => !prevOpen);
  };
  const handleClose =
    (onClick?: (event: MouseEvent | TouchEvent) => void) =>
    (event: MouseEvent | TouchEvent) => {
      if (
        anchorRef.current &&
        anchorRef.current.contains(event.target as Node)
      ) {
        return;
      }

      onClick && onClick(event);
      setOpen(false);
    };
  function handleListKeyDown(event: React.KeyboardEvent) {
    if (event.key === "Tab") {
      event.preventDefault();
      setOpen(false);
    }
  }
  // return focus to the button when we transitioned from !open -> open
  const prevOpen = useRef(open);
  useEffect(() => {
    if (prevOpen.current === true && open === false) {
      anchorRef.current && anchorRef.current.focus();
    }

    prevOpen.current = open;
  }, [open]);

  return (
    <React.Fragment>
      <Button
        disabled={disabled}
        ref={anchorRef}
        href="#"
        aria-controls={open ? menuListId : undefined}
        aria-haspopup="true"
        variant="contained"
        color="secondary"
        startIcon={icon}
        onClick={handleToggle}
      >
        {children}
      </Button>
      <Popper
        className="action-popover"
        open={open}
        anchorEl={anchorRef.current}
        role={undefined}
        transition
        disablePortal
      >
        {({ TransitionProps, placement }) => (
          <Grow
            {...TransitionProps}
            style={{
              transformOrigin:
                placement === "bottom" ? "center top" : "center bottom",
            }}
          >
            <Paper>
              <ClickAwayListener onClickAway={handleClose()}>
                <MenuList
                  autoFocusItem={open}
                  id={menuListId}
                  onKeyDown={handleListKeyDown}
                >
                  {items.map((item) => (
                    <MenuItem
                      key={item.label}
                      onClick={
                        handleClose(
                          item.onClick,
                        ) as unknown as React.MouseEventHandler
                      }
                      disabled={item.disabled}
                      className="option-item"
                    >
                      <span>{item.label}</span>
                      {item.detail && (
                        <span className="option-detail">{item.detail}</span>
                      )}
                    </MenuItem>
                  ))}
                </MenuList>
              </ClickAwayListener>
            </Paper>
          </Grow>
        )}
      </Popper>
    </React.Fragment>
  );
}
