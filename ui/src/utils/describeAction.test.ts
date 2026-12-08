import { expect, test } from "vitest";

import { buildLog } from "./describeAction";
import { makeGameState } from "../test/fixtures";
import type { GameActionRecord } from "./api.types";

const OFFER = [0, 1, 0, 0, 0, 0, 0, 0, 1, 0];
const rec = (color: string, type: string, value: unknown = null) =>
  [[color, type, value], null] as unknown as GameActionRecord;

test("an offer nobody takes is one line, call-off included", () => {
  const gameState = makeGameState({
    action_records: [
      rec("ORANGE", "OFFER_TRADE", OFFER),
      rec("BLUE", "REJECT_TRADE", OFFER),
      rec("WHITE", "REJECT_TRADE", OFFER),
      rec("ORANGE", "CANCEL_TRADE"),
      rec("ORANGE", "END_TURN"),
    ],
  });
  const log = buildLog(gameState);
  expect(log.map((l) => l.type)).toEqual(["OFFER_TRADE", "END_TURN"]);
  expect(log[0].text).toBe("offered 1 🧱 for 1 🌾 · no takers");
});

test("an accepted offer names who took it and keeps the trade itself", () => {
  const confirm = [...OFFER, "WHITE"];
  const gameState = makeGameState({
    action_records: [
      rec("ORANGE", "OFFER_TRADE", OFFER),
      rec("WHITE", "ACCEPT_TRADE", OFFER),
      rec("BLUE", "REJECT_TRADE", OFFER),
      rec("ORANGE", "CONFIRM_TRADE", confirm),
    ],
  });
  const log = buildLog(gameState);
  expect(log.map((l) => l.type)).toEqual(["OFFER_TRADE", "CONFIRM_TRADE"]);
  expect(log[0].text).toBe("offered 1 🧱 for 1 🌾 · White accepted");
});

test("an offer still waiting on replies has no verdict yet", () => {
  const gameState = makeGameState({
    action_records: [rec("ORANGE", "OFFER_TRADE", OFFER), rec("BLUE", "REJECT_TRADE", OFFER)],
  });
  expect(buildLog(gameState)[0].text).toBe("offered 1 🧱 for 1 🌾");
});
