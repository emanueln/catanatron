import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import VolumeUpIcon from "@mui/icons-material/VolumeUp";
import VolumeOffIcon from "@mui/icons-material/VolumeOff";

import { play, setSoundOn, soundOn } from "../utils/sound";

import "./GameHeader.scss";

/**
 * The title bar over the board, with a way back to the setup page.
 * `confirmLeave` asks first, for a game still in progress. Games are saved
 * on the server, so the browser's back button returns to it.
 */
export default function GameHeader({ confirmLeave = false }: { confirmLeave?: boolean }) {
  const navigate = useNavigate();
  const [sound, setSound] = useState(soundOn);
  const toggleSound = () => {
    setSoundOn(!sound);
    setSound(!sound);
    if (!sound) play("yourTurn");
  };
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
      <div className="header-actions">
        <button
          type="button"
          className="sound-toggle"
          onClick={toggleSound}
          aria-label={sound ? "Mute sounds" : "Turn sounds on"}
          title={sound ? "Mute sounds" : "Turn sounds on"}
        >
          {sound ? <VolumeUpIcon fontSize="small" /> : <VolumeOffIcon fontSize="small" />}
        </button>
        <Link to="/" onClick={leave} className="new-game-link">
          ＋ New game
        </Link>
      </div>
    </header>
  );
}
