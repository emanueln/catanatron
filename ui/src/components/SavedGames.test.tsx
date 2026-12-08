import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";

import SavedGames from "./SavedGames";
import * as api from "../utils/apiClient";

vi.mock("../utils/apiClient", () => ({
  listGames: vi.fn(),
  deleteGame: vi.fn(),
}));

afterEach(cleanup);

const game = (id: string, winner: string | null = null) => ({
  game_id: id,
  seats: [
    { color: "RED", key: "HUMAN", name: "Human", is_bot: false },
    { color: "BLUE", key: "CATANATRON", name: "Catanatron", is_bot: true },
  ],
  victory_points: { RED: 3, BLUE: winner ? 10 : 4 },
  vps_to_win: 10,
  num_turns: 12,
  state_index: 40,
  winning_color: winner,
  created_at: null,
  updated_at: null,
});

test("deletes a game after confirming, and keeps it on Keep", async () => {
  vi.mocked(api.listGames).mockResolvedValue([game("a"), game("b", "BLUE")] as any);
  vi.mocked(api.deleteGame).mockResolvedValue();
  render(<MemoryRouter><SavedGames /></MemoryRouter>);

  const trash = await screen.findAllByRole("button", { name: "Delete game" });
  expect(trash).toHaveLength(2);

  // Backing out leaves it alone.
  fireEvent.click(trash[0]);
  expect(screen.getByText(/Delete this game in progress\?/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Keep" }));
  expect(api.deleteGame).not.toHaveBeenCalled();
  expect(screen.getAllByRole("button", { name: "Delete game" })).toHaveLength(2);

  // Confirming deletes it, and only it.
  fireEvent.click(screen.getAllByRole("button", { name: "Delete game" })[1]);
  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  await waitFor(() =>
    expect(screen.getAllByRole("button", { name: "Delete game" })).toHaveLength(1),
  );
  expect(api.deleteGame).toHaveBeenCalledWith("b");
  expect(screen.getByRole("button", { name: "Resume" })).toBeTruthy();
});

test("says so when the delete fails, and keeps the game", async () => {
  vi.mocked(api.listGames).mockResolvedValue([game("a")] as any);
  vi.mocked(api.deleteGame).mockRejectedValue(new Error("500"));
  render(<MemoryRouter><SavedGames /></MemoryRouter>);

  fireEvent.click(await screen.findByRole("button", { name: "Delete game" }));
  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  expect(await screen.findByText(/Couldn't delete that game/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Resume" })).toBeTruthy();
});
