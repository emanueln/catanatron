import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Alert,
  Button,
  Checkbox,
  IconButton,
  MenuItem,
  Select,
  Slider,
  Tooltip,
} from "@mui/material";
import HelpOutlineRoundedIcon from "@mui/icons-material/HelpOutlineRounded";
import { GridLoader } from "react-spinners";
import {
  createGame,
  getPlayers,
  type MapTemplate,
  type PlayerEntry,
  type PlayerKey,
} from "../utils/apiClient";

import "./HomePage.scss";
import SavedGames from "../components/SavedGames";

const MAP_TEMPLATES: MapTemplate[] = ["BASE", "MINI", "TOURNAMENT"];
const PLAYER_COLORS = ["RED", "BLUE", "ORANGE", "WHITE"] as const;

function RuleToggle({
  label,
  help,
  checked,
  onChange,
}: {
  label: string;
  help: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <div className="rule-toggle">
      <label>
        <Checkbox
          className="inline-switch"
          checked={checked}
          onChange={(event) => onChange(event.target.checked)}
        />
        <span>{label}</span>
      </label>
      <Tooltip title={help} arrow enterTouchDelay={0} leaveTouchDelay={3000}>
        <IconButton size="small" className="help-button" aria-label={`${label} help`}>
          <HelpOutlineRoundedIcon fontSize="inherit" />
        </IconButton>
      </Tooltip>
    </div>
  );
}

export default function HomePage() {
  const [loading, setLoading] = useState(false);
  const [mapTemplate, setMapTemplate] = useState<MapTemplate>("BASE");
  const [vpsToWin, setVpsToWin] = useState(10);
  const [discardLimit, setDiscardLimit] = useState(7);
  // Not in the official rules, so off unless asked for.
  const [friendlyRobber, setFriendlyRobber] = useState(false);
  const [startingCardsFromBoth, setStartingCardsFromBoth] = useState(false);
  const [players, setPlayers] = useState<PlayerKey[]>([
    "HUMAN",
    "CATANATRON_PLUS",
    "CATANATRON_PLUS",
    "CATANATRON_PLUS",
  ]);
  const [available, setAvailable] = useState<PlayerEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  // The server decides which players exist; the UI no longer hardcodes them.
  useEffect(() => {
    let cancelled = false;
    getPlayers()
      .then((entries) => {
        if (!cancelled) {
          setAvailable(entries);
          setError(null);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setAvailable([]);
          setError("Could not reach the game server.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const humanKeys = useMemo(
    () => new Set(available.filter((entry) => !entry.is_bot).map((e) => e.key)),
    [available]
  );
  const isHuman = (key: PlayerKey) => humanKeys.has(key);
  const humanCount = players.filter(isHuman).length;
  const hasTooManyHumans = humanCount > 1;

  const handlePlayerChange = (index: number, value: PlayerKey) => {
    if (isHuman(value) && !isHuman(players[index]) && humanCount >= 1) {
      return;
    }

    setPlayers((current) =>
      current.map((player, playerIndex) =>
        playerIndex === index ? value : player
      )
    );
  };

  const defaultBotKey = useMemo(() => {
    if (available.some((entry) => entry.key === "CATANATRON_PLUS")) {
      return "CATANATRON_PLUS";
    }
    if (available.some((entry) => entry.key === "W")) {
      return "W";
    }
    return available.find((entry) => entry.is_bot)?.key ?? "CATANATRON";
  }, [available]);

  const handleAddPlayer = () => {
    setPlayers((current) =>
      current.length >= 4 ? current : [...current, defaultBotKey]
    );
  };

  const handleRemovePlayer = (index: number) => {
    setPlayers((current) =>
      current.length <= 2
        ? current
        : current.filter((_, playerIndex) => playerIndex !== index)
    );
  };

  const handleCreateGame = async () => {
    if (hasTooManyHumans) {
      return;
    }

    setError(null);
    setLoading(true);
    try {
      const gameId = await createGame({
        players,
        mapTemplate,
        vpsToWin,
        discardLimit,
        friendlyRobber,
        startingCardsFromBoth,
      });
      navigate("/games/" + gameId);
    } catch (err: any) {
      setError(
        err?.response?.data?.description ||
          err?.message ||
          "Failed to create game."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="home-page">
      <div className="home-page__inner">
        <h1 className="logo">Catanatron</h1>
        {!loading ? (
          <div className="setup-card">
            <p className="setup-note">Official rules, hidden hands. House rules are optional.</p>
            {error && (
              <Alert severity="error" className="players-alert">
                {error}
              </Alert>
            )}

            <div className="control-group">
              <div className="control-header">
                <span>Map Template</span>
                <strong>{mapTemplate}</strong>
              </div>
              <div className="map-template-buttons">
                {MAP_TEMPLATES.map((value) => (
                  <Button
                    key={value}
                    variant="contained"
                    onClick={() => setMapTemplate(value)}
                    className={`choice-button ${
                      mapTemplate === value ? "selected" : ""
                    }`}
                  >
                    {value}
                  </Button>
                ))}
              </div>
            </div>

            <div className="control-row">
              <div className="control-group compact-control">
                <div className="control-header">
                  <span>Points to Win</span>
                  <strong>{vpsToWin}</strong>
                </div>
                <Slider
                  value={vpsToWin}
                  min={3}
                  max={20}
                  step={1}
                  marks
                  valueLabelDisplay="auto"
                  onChange={(_, value) => setVpsToWin(value as number)}
                />
              </div>

              <div className="control-group compact-control">
                <div className="control-header">
                  <span>Card Discard Limit</span>
                  <strong>{discardLimit}</strong>
                </div>
                <Slider
                  value={discardLimit}
                  min={5}
                  max={20}
                  step={1}
                  marks
                  valueLabelDisplay="auto"
                  onChange={(_, value) => setDiscardLimit(value as number)}
                />
              </div>
            </div>

            <div className="control-group">
              <div className="control-header">
                <span>House rules</span>
              </div>
              <div className="rule-toggles">
                <RuleToggle
                  label="Friendly Robber"
                  help="Players with 2 or fewer points are protected: the robber can't go on their tiles. Early on, that can leave only the desert and your own tiles."
                  checked={friendlyRobber}
                  onChange={setFriendlyRobber}
                />
                <RuleToggle
                  label="Starting cards from both settlements"
                  help="Normally only your second starting settlement pays out, one card per resource it borders. With this on, your first one does too."
                  checked={startingCardsFromBoth}
                  onChange={setStartingCardsFromBoth}
                />
              </div>
            </div>

            <div className="control-group">
              <div className="control-header">
                <span>Players</span>
                <strong>{players.length}/4</strong>
              </div>
              {hasTooManyHumans && (
                <Alert severity="error" className="players-alert">
                  Only one Human player is allowed.
                </Alert>
              )}
              <div className="players-list">
                {players.map((player, index) => (
                  <div className="player-row" key={index}>
                    <div className="player-meta">
                      <span className="player-label">Player {index + 1}</span>
                      <span
                        className={`player-color-chip ${PLAYER_COLORS[index].toLowerCase()}`}
                      >
                        {PLAYER_COLORS[index]}
                      </span>
                    </div>
                    <Select
                      size="small"
                      fullWidth
                      // Until the list of players arrives, show nothing
                      // rather than a value the menu doesn't have yet.
                      value={available.some((o) => o.key === player) ? player : ""}
                      displayEmpty
                      onChange={(event) =>
                        handlePlayerChange(
                          index,
                          event.target.value as PlayerKey
                        )
                      }
                    >
                      {available.map((option) => (
                        <MenuItem
                          key={option.key}
                          value={option.key}
                          disabled={
                            isHuman(option.key) &&
                            humanCount >= 1 &&
                            !isHuman(player)
                          }
                        >
                          {option.name}
                        </MenuItem>
                      ))}
                    </Select>
                    <Button
                      variant="text"
                      className="remove-player-btn"
                      disabled={players.length <= 2}
                      onClick={() => handleRemovePlayer(index)}
                    >
                      Remove
                    </Button>
                  </div>
                ))}
              </div>

              <Button
                variant="contained"
                className="add-player-btn"
                disabled={players.length >= 4}
                onClick={handleAddPlayer}
              >
                Add Player
              </Button>
            </div>

            <Button
              variant="contained"
              color="primary"
              className="start-btn"
              disabled={hasTooManyHumans}
              onClick={handleCreateGame}
            >
              Start
            </Button>
          </div>
        ) : (
          <GridLoader
            className="loader"
            color="#ffffff"
            size={60}
          />
        )}
        {!loading && <SavedGames />}
        <div className="page-end-spacer" aria-hidden="true" />
      </div>
    </div>
  );
}
