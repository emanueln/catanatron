import type { PlayerGain } from "../utils/gains";
import { RESOURCE_INFO, RESOURCE_ORDER } from "../utils/resources";

import "./GainsBubble.scss";

/** "+2 🌲 +1 🌾" floating up and fading, once per roll. */
export default function GainsBubble({
  gain,
  rollIndex,
  className,
}: {
  gain: PlayerGain | undefined;
  rollIndex: number | undefined;
  className?: string;
}) {
  if (!gain || rollIndex === undefined) return null;
  return (
    <div key={rollIndex} className={`gains-bubble ${className ?? ""}`}>
      {gain.cards
        ? RESOURCE_ORDER.filter((r) => gain.cards![r]).map((r) => (
            <span key={r}>
              +{gain.cards![r]} {RESOURCE_INFO[r].icon}
            </span>
          ))
        : <span>+{gain.count} 🂠</span>}
    </div>
  );
}
