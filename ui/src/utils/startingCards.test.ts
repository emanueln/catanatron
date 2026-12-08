import { expect, test } from "vitest";

import { describeActionRecord } from "./describeAction";
import { computeRollGains } from "./gains";
import { makeGameState } from "../test/fixtures";
import type { GameActionRecord } from "./api.types";

const settle = (result: unknown) =>
  [["BLUE", "BUILD_SETTLEMENT", 0], result] as unknown as GameActionRecord;

test("a starting settlement's log line lists the cards it brought in", () => {
  const gameState = makeGameState();
  expect(describeActionRecord(gameState, settle(["WOOD", "WHEAT", "WOOD"])).text).toBe(
    "built a settlement and collected 2 🌲 1 🌾",
  );
  expect(describeActionRecord(gameState, settle([])).text).toBe(
    "built a settlement, but it borders no resources to collect",
  );
  expect(describeActionRecord(gameState, settle(null)).text).toBe("built a settlement");
});

test("starting cards float up like a roll's", () => {
  const prev = makeGameState({
    state_index: 7,
    player_state: { ...makeGameState().player_state, P1_WOOD_IN_HAND: 0, P1_WHEAT_IN_HAND: 0 },
  });
  const next = makeGameState({
    state_index: 8,
    action_records: [settle(["WOOD", "WHEAT"])],
    player_state: { ...prev.player_state, P1_WOOD_IN_HAND: 1, P1_WHEAT_IN_HAND: 1 },
  });
  const gains = computeRollGains(prev, next);
  expect(gains?.dice).toBeNull();
  expect(gains?.byColor.BLUE).toEqual({ cards: { WOOD: 1, WHEAT: 1 }, count: 2 });

  // A settlement built during play (no cards collected) is not a gain.
  const later = makeGameState({ ...next, state_index: 9, action_records: [settle(null)] });
  expect(computeRollGains(next, later)).toBeNull();
});
