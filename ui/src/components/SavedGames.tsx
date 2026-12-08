import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button, IconButton, Tooltip } from "@mui/material";
import DeleteOutlineRoundedIcon from "@mui/icons-material/DeleteOutlineRounded";

import { deleteGame, listGames, type SavedGame } from "../utils/apiClient";
import { PLAYER_COLOR_HEX, colorName } from "../utils/resources";

import "./SavedGames.scss";

function ago(iso: string | null): string {
  if (!iso) return "";
  // SQLite drops the timezone; the server always writes UTC.
  const then = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z").getTime();
  const minutes = Math.round((Date.now() - then) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days === 1 ? "yesterday" : `${days} days ago`;
}

const SHOWN = 6;

export default function SavedGames() {
  const navigate = useNavigate();
  const [games, setGames] = useState<SavedGame[] | null>(null);
  const [showAll, setShowAll] = useState(false);
  /** The row asking "Delete this game?", and the one being deleted. */
  const [confirming, setConfirming] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const remove = async (gameId: string) => {
    setDeleting(gameId);
    setError(null);
    try {
      await deleteGame(gameId);
      setGames((current) => (current ?? []).filter((g) => g.game_id !== gameId));
    } catch {
      setError("Couldn't delete that game. Try again?");
    } finally {
      setDeleting(null);
      setConfirming(null);
    }
  };

  useEffect(() => {
    listGames()
      .then(setGames)
      .catch(() => setGames([]));
  }, []);

  // Only games with someone at the table and at least the opening placed.
  const visible = (games ?? []).filter((g) => g.state_index > 0);
  if (visible.length === 0) return null;
  const list = showAll ? visible : visible.slice(0, SHOWN);

  return (
    <section className="saved-games">
      <h2>Your games</h2>
      <ul>
        {list.map((g) => {
          const human = g.seats.find((s) => !s.is_bot)?.color;
          const status = g.winning_color
            ? g.winning_color === human
              ? "You won"
              : `${colorName(g.winning_color)} won`
            : "In progress";
          if (confirming === g.game_id) {
            return (
              <li key={g.game_id} className="confirm">
                <span className="confirm-text">
                  Delete this game{g.winning_color ? "" : " in progress"}? This can't be undone.
                </span>
                <div className="confirm-actions">
                  <Button
                    size="small"
                    color="inherit"
                    onClick={() => setConfirming(null)}
                    disabled={deleting === g.game_id}
                  >
                    Keep
                  </Button>
                  <Button
                    size="small"
                    variant="contained"
                    color="primary"
                    onClick={() => remove(g.game_id)}
                    disabled={deleting === g.game_id}
                  >
                    {deleting === g.game_id ? "Deleting…" : "Delete"}
                  </Button>
                </div>
              </li>
            );
          }
          return (
            <li key={g.game_id} className={g.winning_color ? "finished" : "active"}>
              <div className="game-main">
                <span className={`status ${g.winning_color === human && human ? "won" : ""}`}>
                  {g.winning_color ? "🏆 " : "⏳ "}
                  {status}
                </span>
                <span className="meta">
                  Turn {g.num_turns} · {ago(g.updated_at)}
                </span>
              </div>
              <div className="game-seats">
                {g.seats.map((s) => (
                  <span
                    key={s.color}
                    className="seat"
                    title={`${s.is_bot ? s.name : "You"} (${colorName(s.color)})`}
                  >
                    <span className="dot" style={{ background: PLAYER_COLOR_HEX[s.color] }} />
                    {s.is_bot ? "" : "You "}
                    {g.victory_points[s.color] ?? 0}
                  </span>
                ))}
              </div>
              <Button
                size="small"
                variant={g.winning_color ? "outlined" : "contained"}
                color={g.winning_color ? "inherit" : "secondary"}
                onClick={() => navigate(`/games/${g.game_id}`)}
              >
                {g.winning_color ? "View" : "Resume"}
              </Button>
              <Tooltip title="Delete game" arrow>
                <IconButton
                  size="small"
                  className="delete-game"
                  aria-label="Delete game"
                  onClick={() => setConfirming(g.game_id)}
                >
                  <DeleteOutlineRoundedIcon fontSize="small" />
                </IconButton>
              </Tooltip>
            </li>
          );
        })}
      </ul>
      {error && <p className="saved-games-error">{error}</p>}
      {visible.length > SHOWN && (
        <button className="show-more" onClick={() => setShowAll(!showAll)}>
          {showAll ? "Show fewer" : `Show all ${visible.length}`}
        </button>
      )}
    </section>
  );
}
