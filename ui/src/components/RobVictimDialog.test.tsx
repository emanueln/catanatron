import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import RobVictimDialog from "./RobVictimDialog";
import { makeGameState } from "../test/fixtures";
import type { GameAction } from "../utils/api.types";

afterEach(cleanup);

test("lists each player on the tile and robs the one picked", () => {
  const gameState = makeGameState({
    colors: ["RED", "BLUE", "ORANGE"],
    bot_colors: ["RED", "ORANGE"],
    seats: [
      { color: "RED", key: "CATANATRON", name: "Catanatron", is_bot: true },
      { color: "BLUE", key: "HUMAN", name: "You", is_bot: false },
      { color: "ORANGE", key: "AB", name: "AlphaBeta", is_bot: true },
    ],
    player_state: {
      P0_NUM_RESOURCES_IN_HAND: 4,
      P0_VICTORY_POINTS: 5,
      P2_NUM_RESOURCES_IN_HAND: 1,
      P2_VICTORY_POINTS: 3,
    },
  });
  const choices = [
    ["BLUE", "MOVE_ROBBER", [[0, 0, 0], "RED", null]],
    ["BLUE", "MOVE_ROBBER", [[0, 0, 0], "ORANGE", null]],
  ] as unknown as GameAction[];
  const onChoose = vi.fn();

  render(
    <RobVictimDialog choices={choices} gameState={gameState} onChoose={onChoose} onCancel={() => {}} />
  );

  expect(screen.getByRole("button", { name: "Rob Red" })).toHaveTextContent("Catanatron");
  expect(screen.getByRole("button", { name: "Rob Red" })).toHaveTextContent("4 cards");
  fireEvent.click(screen.getByRole("button", { name: "Rob Orange" }));
  expect(onChoose).toHaveBeenCalledWith(choices[1]);
});

test("counts the cards of a hand shown card by card", () => {
  const gameState = makeGameState({
    player_state: { P0_WOOD_IN_HAND: 2, P0_ORE_IN_HAND: 3, P0_VICTORY_POINTS: 2 },
  });
  const choices = [["BLUE", "MOVE_ROBBER", [[0, 0, 0], "RED", null]]] as unknown as GameAction[];
  render(<RobVictimDialog choices={choices} gameState={gameState} onChoose={() => {}} onCancel={() => {}} />);
  expect(screen.getByRole("button", { name: "Rob Red" })).toHaveTextContent("5 cards");
});

test("stays closed when there is nothing to choose", () => {
  render(
    <RobVictimDialog choices={null} gameState={makeGameState()} onChoose={() => {}} onCancel={() => {}} />
  );
  expect(screen.queryByText("Who do you rob?")).toBeNull();
});
