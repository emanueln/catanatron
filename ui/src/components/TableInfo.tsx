import type { GameState } from "../utils/api.types";
import {
  BUILD_COSTS,
  RESOURCE_INFO,
  RESOURCE_ORDER,
  costIcons,
} from "../utils/resources";

import "./TableInfo.scss";

/** The bank, the development deck, and what everything costs. */
export default function TableInfo({ gameState }: { gameState: GameState }) {
  const bank = gameState.resource_freqdeck ?? [];
  const devDeck = Object.values(gameState.development_listdeck ?? {}).reduce(
    (n: number, c) => n + (c as number),
    0,
  );
  return (
    <div className="table-info">
      <section className="info-panel">
        <h3>Bank</h3>
        <div className="bank-cards">
          {RESOURCE_ORDER.map((r, i) => (
            <div
              key={r}
              className={`bank-card ${bank[i] <= 3 ? "low" : ""}`}
              style={{ background: RESOURCE_INFO[r].color }}
              title={`${bank[i]} ${RESOURCE_INFO[r].label} left in the bank`}
            >
              <span>{RESOURCE_INFO[r].icon}</span>
              <b>{bank[i]}</b>
            </div>
          ))}
          <div className="bank-card dev" title={`${devDeck} development cards left`}>
            <span>📜</span>
            <b>{devDeck}</b>
          </div>
        </div>
      </section>
      <section className="info-panel">
        <h3>Building costs</h3>
        <ul className="costs">
          {BUILD_COSTS.map((b) => (
            <li key={b.key}>
              <span className="cost-name">
                {b.icon} {b.label}
              </span>
              <span className="cost-icons">{costIcons(b.cost)}</span>
              <small>{b.points}</small>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
