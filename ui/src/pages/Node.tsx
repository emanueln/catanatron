import cn from "classnames";

import { tilePixelVector, getNodeDelta, SQRT3, type CubeCoordinate } from "../utils/coordinates";
import type { Building, Color, Direction } from "../utils/api.types";
import { PLAYER_COLOR_HEX } from "../utils/resources";

type BuildingProps<T = Color | null> = {
  color: T;
  building: T extends Color ? Building : null;
};

function Building({ building, color }: BuildingProps) {
  const fill = color ? PLAYER_COLOR_HEX[color] : "#fff";
  if (building === "CITY") {
    return (
      <svg className={cn("piece city", color)} viewBox="0 0 40 36">
        <path
          d="M3 34 V18 L11 11 L19 18 V12 H23 V6 L29 1 L35 6 V34 Z"
          fill={fill}
          stroke="#2a1d12"
          strokeWidth="2.4"
          strokeLinejoin="round"
        />
        <path d="M3 18 H19 M23 12 H35" stroke="#2a1d12" strokeWidth="1.2" opacity=".35" />
        <rect x="8.5" y="23" width="5" height="6" rx="1" fill="#2a1d12" opacity=".55" />
        <rect x="26.5" y="13" width="4" height="5" rx="1" fill="#2a1d12" opacity=".55" />
        <rect x="26.5" y="24" width="4" height="5" rx="1" fill="#2a1d12" opacity=".55" />
      </svg>
    );
  }
  return (
    <svg className={cn("piece settlement", color)} viewBox="0 0 30 30">
      <path
        d="M3 28 V13 L15 3 L27 13 V28 Z"
        fill={fill}
        stroke="#2a1d12"
        strokeWidth="2.4"
        strokeLinejoin="round"
      />
      <rect x="12" y="18" width="6" height="10" rx="1" fill="#2a1d12" opacity=".55" />
    </svg>
  );
}

type NodeProps = {
  center: [number, number];
  size: number;
  coordinate: CubeCoordinate;
  direction: Direction;
  building: Building | null;
  color: Color | null;
  flashing: boolean;
  /** Built by someone else since your last turn. */
  fresh?: boolean;
  onClick: React.MouseEventHandler<HTMLDivElement>;
};

export default function Node({
  center,
  size,
  coordinate,
  direction,
  building,
  color,
  flashing,
  fresh = false,
  onClick,
}: NodeProps) {
  const [centerX, centerY] = center;
  const w = SQRT3 * size;
  const h = 2 * size;
  const [tileX, tileY] = tilePixelVector(coordinate, size, centerX, centerY);
  const [deltaX, deltaY] = getNodeDelta(direction, w, h);
  const x = tileX + deltaX;
  const y = tileY + deltaY;

  return (
    <div
      className={cn("node", { fresh: fresh && !!color })}
      style={{
        width: size * 0.5,
        height: size * 0.5,
        left: x,
        top: y,
        transform: `translateY(-50%) translateX(-50%)`,
      }}
      onClick={onClick}
    >
      {color && <Building key={building} building={building} color={color} />}
      {flashing && <div className="pulse"></div>}
    </div>
  );
}
