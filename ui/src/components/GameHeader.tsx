import { Link, useNavigate } from "react-router-dom";

import "./GameHeader.scss";

/**
 * The title bar over the board, with a way back to the setup page.
 * `confirmLeave` asks first, for a game still in progress. Games are saved
 * on the server, so the browser's back button returns to it.
 */
export default function GameHeader({ confirmLeave = false }: { confirmLeave?: boolean }) {
  const navigate = useNavigate();
  const leave = (event: React.MouseEvent) => {
    event.preventDefault();
    if (
      !confirmLeave ||
      window.confirm(
        "Leave this game and set up a new one?\n\nThis game is saved; the browser's Back button brings you back to it.",
      )
    ) {
      navigate("/");
    }
  };
  return (
    <header className="game-header">
      <h1 className="logo">
        <Link to="/" onClick={leave} title="Back to game setup">
          Catanatron
        </Link>
      </h1>
      <Link to="/" onClick={leave} className="new-game-link">
        ＋ New game
      </Link>
    </header>
  );
}
