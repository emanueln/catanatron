import cn from "classnames";
import { type PlayerState } from "../utils/api.types";
import { type Card } from "../utils/api.types";
import { RESOURCE_INFO, RESOURCE_ORDER } from "../utils/resources";

// TODO - do we need to split the SCSS for this component?
import "./PlayerStateBox.scss";

const DEV_CARDS: { card: Card; short: string; label: string; icon: string }[] = [
  { card: "KNIGHT", short: "Knight", label: "Knight", icon: "⚔️" },
  { card: "VICTORY_POINT", short: "VP", label: "Victory Point", icon: "⭐" },
  { card: "MONOPOLY", short: "Monopoly", label: "Monopoly", icon: "💰" },
  { card: "YEAR_OF_PLENTY", short: "Plenty", label: "Year of Plenty", icon: "🎁" },
  { card: "ROAD_BUILDING", short: "Roads", label: "Road Building", icon: "🛤️" },
];

export default function ResourceCards({
  playerState,
  playerKey,
  compact = false,
}: {
  playerState: PlayerState;
  playerKey: string;
  compact?: boolean;
}) {
  const amount = (card: Card) => playerState[`${playerKey}_${card}_IN_HAND`];

  // Seen from another seat, this hand arrives as two counts instead of cards.
  if (amount("WOOD") === undefined) {
    return (
      <FaceDownCards
        compact={compact}
        resources={playerState[`${playerKey}_NUM_RESOURCES_IN_HAND`] ?? 0}
        developments={
          playerState[`${playerKey}_NUM_DEVELOPMENT_CARDS_IN_HAND`] ?? 0
        }
      />
    );
  }

  const resources = RESOURCE_ORDER.filter((r) => amount(r) > 0);
  const devs = DEV_CARDS.filter(({ card }) => amount(card) > 0);
  return (
    <div className={cn("resource-cards", { compact })} title="Cards in hand">
      {resources.length === 0 && devs.length === 0 && (
        <span className="empty-hand">No cards</span>
      )}
      {resources.map((r) => (
        <div
          key={r}
          className={`card resource-card ${r.toLowerCase()}`}
          style={{ background: RESOURCE_INFO[r].color }}
          title={`${amount(r)} ${RESOURCE_INFO[r].label}`}
        >
          <span className="card-icon">{RESOURCE_INFO[r].icon}</span>
          <span className="card-count">{amount(r)}</span>
        </div>
      ))}
      {devs.length > 0 && resources.length > 0 && <div className="separator" />}
      {devs.map(({ card, short, label, icon }) => (
        <div
          key={card}
          className="card dev-card"
          title={`${amount(card)} ${label} card(s)`}
        >
          <span className="card-icon">{icon}</span>
          <span className="card-count">{amount(card)}</span>
          {!compact && <span className="card-label">{short}</span>}
        </div>
      ))}
    </div>
  );
}

function FaceDownCards({
  resources,
  developments,
  compact,
}: {
  resources: number;
  developments: number;
  compact: boolean;
}) {
  return (
    <div className={cn("resource-cards", { compact })} title="Cards in hand">
      {resources !== 0 && (
        <div
          className="card facedown-card"
          title={resources + " resource card(s), face down"}
        >
          <span className="card-icon">🂠</span>
          <span className="card-count">{resources}</span>
        </div>
      )}
      {developments !== 0 && (
        <div
          className="card dev-card"
          title={developments + " development card(s), face down"}
        >
          <span className="card-icon">📜</span>
          <span className="card-count">{developments}</span>
        </div>
      )}
      {resources === 0 && developments === 0 && !compact && (
        <span className="empty-hand">No cards</span>
      )}
    </div>
  );
}
