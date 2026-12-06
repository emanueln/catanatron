import { expect, test } from "vitest";

import { cueFor } from "./sound";
import { makeGameState } from "../test/fixtures";
import type { GameActionRecord, GameState } from "./api.types";

const rec = (color: string, type: string, result: unknown = null) =>
  [[color, type, null], result] as unknown as GameActionRecord;

const after = (prev: GameState, records: GameActionRecord[], extra: Partial<GameState> = {}) =>
  ({ ...prev, ...extra, action_records: [...prev.action_records, ...records] }) as GameState;

test("a bot's roll rattles the dice; a build outranks it", () => {
  const prev = makeGameState({ current_color: "RED" });
  expect(cueFor(prev, after(prev, [rec("RED", "ROLL", [3, 4])]), "BLUE")).toBe("dice");
  expect(
    cueFor(prev, after(prev, [rec("RED", "ROLL", [3, 4]), rec("RED", "BUILD_CITY")]), "BLUE"),
  ).toBe("city");
});

test("your turn chimes only when a turn really passes to you", () => {
  const prev = makeGameState({ current_color: "RED", is_initial_build_phase: false });
  const handedBack = after(prev, [rec("RED", "REJECT_TRADE")], { current_color: "BLUE" });
  expect(cueFor(prev, handedBack, "BLUE")).toBeNull();
  const yours = after(prev, [rec("RED", "END_TURN")], { current_color: "BLUE" });
  expect(cueFor(prev, yours, "BLUE")).toBe("yourTurn");
});

test("nothing for a different game or going backwards", () => {
  const prev = makeGameState();
  expect(cueFor(prev, prev, "BLUE")).toBeNull();
  expect(cueFor(null, prev, "BLUE")).toBeNull();
});

test("the end of the game: a win for you, a loss otherwise", () => {
  const prev = makeGameState({ winning_color: null });
  const won = after(prev, [rec("BLUE", "BUILD_CITY")], { winning_color: "BLUE" });
  expect(cueFor(prev, won, "BLUE")).toBe("win");
  expect(cueFor(prev, { ...won, winning_color: "RED" } as GameState, "BLUE")).toBe("lose");
});
