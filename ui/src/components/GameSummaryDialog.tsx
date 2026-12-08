import { useMemo } from "react";
import { Link } from "react-router-dom";
import { Button, Dialog, DialogActions, DialogContent, DialogTitle } from "@mui/material";

import type { Color, GameState } from "../utils/api.types";
import { computeGameStats, expectedRolls, topResource } from "../utils/summary";
import { describeVps, vpBreakdown } from "../utils/tableInfo";
import { PLAYER_COLOR_HEX, RESOURCE_INFO, colorName } from "../utils/resources";
import { getHumanColor } from "../utils/stateUtils";

import "./GameSummaryDialog.scss";

export default function GameSummaryDialog({
  open,
  onClose,
  gameState,
}: {
  open: boolean;
  onClose: () => void;
  gameState: GameState;
}) {
  const stats = useMemo(() => computeGameStats(gameState), [gameState]);
  const human = getHumanColor(gameState);
  const winner = gameState.winning_color as Color;
  const seatName = (c: Color) => gameState.seats?.find((s) => s.color === c)?.name;
  const name = (c: Color) => (c === human ? "You" : colorName(c));
  const ranked = [...gameState.colors].sort(
    (a, b) => vpBreakdown(gameState, b).total - vpBreakdown(gameState, a).total,
  );
  const maxCount = Math.max(
    1,
    ...stats.diceCounts.slice(2),
    ...[2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12].map((n) => expectedRolls(n, stats.rolls)),
  );

  return (
    <Dialog open={open} onClose={onClose} className="summary-dialog" maxWidth="md" fullWidth>
      <DialogTitle>
        <span className="trophy">🏆</span>
        {winner === human ? "You win!" : `${colorName(winner)} wins`}
        <small>
          {gameState.num_turns} turns · {stats.rolls} rolls
        </small>
      </DialogTitle>
      <DialogContent>
        <table className="standings">
          <thead>
            <tr>
              <th>Player</th>
              <th>VP</th>
              <th className="wide">Points from</th>
              <th title="Cards collected from dice rolls">Produced</th>
              <th title="Times they robbed someone / were robbed">
                Robber<small>stole / lost</small>
              </th>
              <th title="Trades with players / with the bank">
                Trades<small>players / bank</small>
              </th>
            </tr>
          </thead>
          <tbody>
            {ranked.map((c) => {
              const b = vpBreakdown(gameState, c);
              const s = stats.byColor[c];
              const top = topResource(s);
              return (
                <tr key={c} className={c === winner ? "winner" : ""}>
                  <td>
                    <span className="dot" style={{ background: PLAYER_COLOR_HEX[c] }} />
                    <b>{name(c)}</b>
                    {c !== human && seatName(c) && <small> {seatName(c)}</small>}
                  </td>
                  <td className="vp">{b.total}</td>
                  <td className="wide">{describeVps(b)}</td>
                  <td>
                    {s.producedTotal}
                    {top && <small> mostly {RESOURCE_INFO[top].icon}</small>}
                  </td>
                  <td>
                    {s.robbedOthers} / {s.wasRobbed}
                  </td>
                  <td>
                    {s.playerTrades} / {s.bankTrades}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>

        <h3>Dice rolls</h3>
        <div className="histogram">
          {[2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12].map((n) => {
            const count = stats.diceCounts[n];
            const expected = expectedRolls(n, stats.rolls);
            return (
              <div className="bar-col" key={n} title={`${n}: rolled ${count}×, expected ${expected.toFixed(1)}`}>
                <div className="bar-area">
                  <div className={`bar ${n === 7 ? "seven" : ""}`} style={{ height: `${(count / maxCount) * 100}%` }}>
                    <span>{count}</span>
                  </div>
                  <div className="expected" style={{ bottom: `${(expected / maxCount) * 100}%` }} />
                </div>
                <div className={`bar-label ${n === 6 || n === 8 ? "hot" : ""}`}>{n}</div>
              </div>
            );
          })}
        </div>
        <p className="note">
          Bars are actual rolls; the dashed line is what fair dice would average. Production counts
          dice payouts only.
        </p>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} color="inherit">
          Look at the board
        </Button>
        <Button component={Link} to="/" variant="contained" color="primary">
          New game
        </Button>
      </DialogActions>
    </Dialog>
  );
}
