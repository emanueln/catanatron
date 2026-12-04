import React, { createContext, useReducer } from "react";
import ACTIONS from "./actions";
import { type Color, type GameState } from "./utils/api.types";
import { computeRollGains, type RollGains } from "./utils/gains";

export type Perspective = Color | "HUMAN" | null;

export type CatanState = {
  gameState: GameState | null; // TODO
  /** Whose eyes to see the table through. "HUMAN" (the default) is the human
   * player's seat: everyone else's cards, development cards included, show
   * only as counts, until the game ends. null watches as a spectator, with
   * every hand face up. */
  perspective: Perspective;
  freeRoadsAvailable: number;
  isBuildingRoad: boolean;
  isBuildingSettlement: boolean;
  isBuildingCity: boolean;
  isLeftDrawerOpen: boolean;
  isRightDrawerOpen: boolean;
  isPlayingMonopoly: boolean;
  isPlayingYearOfPlenty: boolean;
  isRoadBuilding: boolean;
  isMovingRobber: boolean;
  /** What the most recent roll gave each player, if we saw it happen. */
  lastGains: RollGains | null;
};
type ReducerAction = {
  type: keyof typeof ACTIONS;
  data?: any; // TODO find exact types
};

const NOT_BUILDING = {
  isBuildingRoad: false,
  isBuildingSettlement: false,
  isBuildingCity: false,
};

const initialState: CatanState = {
  gameState: null,
  perspective: "HUMAN",
  // UI
  isBuildingRoad: false,
  isBuildingSettlement: false,
  isBuildingCity: false,
  isLeftDrawerOpen: false,
  isRightDrawerOpen: false,
  isPlayingMonopoly: false,
  isPlayingYearOfPlenty: false,
  isRoadBuilding: false,
  freeRoadsAvailable: 0,
  isMovingRobber: false,
  lastGains: null,
} as const;

const store = createContext<{
  state: CatanState;
  dispatch: React.ActionDispatch<[action: ReducerAction]>;
}>({ state: initialState, dispatch: () => {} });
const { Provider } = store;

const StateProvider = ({ children }: { children: React.ReactNode }) => {
  const [state, dispatch] = useReducer(
    (state: CatanState, action: ReducerAction) => {
      switch (action.type) {
        case ACTIONS.SET_PERSPECTIVE:
          return { ...state, perspective: action.data };
        case ACTIONS.SET_LEFT_DRAWER_OPENED:
          return { ...state, isLeftDrawerOpen: action.data };
        case ACTIONS.SET_RIGHT_DRAWER_OPENED:
          return { ...state, isRightDrawerOpen: action.data };
        case ACTIONS.SET_GAME_STATE:
          return {
            ...state,
            gameState: action.data,
            // Kept until the next roll; the popups fade out on their own.
            lastGains:
              computeRollGains(state.gameState, action.data) ??
              (state.gameState?.game?.id === action.data?.game?.id
                ? state.lastGains
                : null),
            // Lazy way of turning these off
            isBuildingRoad: false,
            isBuildingSettlement: false,
            isBuildingCity: false,
            isRoadBuilding:
              state.isRoadBuilding && state.freeRoadsAvailable > 0,
            freeRoadsAvailable: state.isRoadBuilding
              ? state.freeRoadsAvailable - 1
              : 0,
            isPlayingMonopoly: false,
            isPlayingYearOfPlenty: false,
            isMovingRobber: false,
          };
        // One build at a time: picking another replaces it.
        case ACTIONS.TOGGLE_BUILDING_ROAD:
          return { ...state, ...NOT_BUILDING, isBuildingRoad: !state.isBuildingRoad };
        case ACTIONS.SET_IS_BUILDING_SETTLEMENT:
          return { ...state, ...NOT_BUILDING, isBuildingSettlement: true };
        case ACTIONS.SET_IS_BUILDING_CITY:
          return { ...state, ...NOT_BUILDING, isBuildingCity: true };
        case ACTIONS.CANCEL_BUILD:
          return { ...state, ...NOT_BUILDING };
        case ACTIONS.SET_IS_PLAYING_MONOPOLY:
          return { ...state, isPlayingMonopoly: true };
        case ACTIONS.CANCEL_MONOPOLY:
          return { ...state, isPlayingMonopoly: false };
        case ACTIONS.SET_IS_PLAYING_YEAR_OF_PLENTY:
          return { ...state, isPlayingYearOfPlenty: true };
        case ACTIONS.CANCEL_YEAR_OF_PLENTY:
          return { ...state, isPlayingYearOfPlenty: false };
        case ACTIONS.PLAY_ROAD_BUILDING:
          return {
            ...state,
            isRoadBuilding: true,
            freeRoadsAvailable: 2,
          };
        case ACTIONS.SET_IS_MOVING_ROBBER:
          return { ...state, isMovingRobber: true };
        default:
          throw new Error("Unknown Reducer Action: " + action.type);
      }
    },
    initialState
  );

  return <Provider value={{ state, dispatch }}>{children}</Provider>;
};

export { store, StateProvider };
