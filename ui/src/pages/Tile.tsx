import cn from "classnames";

import "./Tile.scss";
import brickTile from "../assets/tile_brick.svg";
import desertTile from "../assets/tile_desert.svg";
import grainTile from "../assets/tile_wheat.svg";
import lumberTile from "../assets/tile_wood.svg";
import oreTile from "../assets/tile_ore.svg";
import woolTile from "../assets/tile_sheep.svg";
import { SQRT3, getNodeDelta, tilePixelVector } from "../utils/coordinates";
import {
  type Direction,
  type ResourceCard,
  type Tile,
} from "../utils/api.types";
import { RESOURCE_INFO } from "../utils/resources";

type NumberTokenProps = {
  number: number;
  size: number;
  className?: string;
  flashing?: boolean;
};

const PIPS: Record<number, number> = {
  2: 1, 12: 1, 3: 2, 11: 2, 4: 3, 10: 3, 5: 4, 9: 4, 6: 5, 8: 5,
};

export function NumberToken({ number, size, className, flashing }: NumberTokenProps) {
  const diameter = size * 0.66;
  return (
    <div
      className={cn("number-token", className, {
        flashing: flashing,
        "number-token-red": number === 6 || number === 8,
      })}
      style={{
        width: diameter,
        height: diameter,
        fontSize: diameter * 0.42,
      }}
    >
      <div className="number">{number}</div>
      <div className="pips">
        {Array.from({ length: PIPS[number] ?? 0 }, (_, i) => (
          <span key={i} />
        ))}
      </div>
    </div>
  );
}

const RESOURCES: { [K in ResourceCard]: string } = {
  BRICK: brickTile,
  SHEEP: woolTile,
  ORE: oreTile,
  WOOD: lumberTile,
  WHEAT: grainTile,
} as const;

/** The two corners (of the port's sea hex) where its harbor sits. Mirrors
 * PORT_DIRECTION_TO_NODEREFS in catanatron/models/map.py. */
const PORT_CORNERS: Partial<Record<Direction, [Direction, Direction]>> = {
  WEST: ["NORTHWEST", "SOUTHWEST"],
  NORTHWEST: ["NORTH", "NORTHWEST"],
  NORTHEAST: ["NORTHEAST", "NORTH"],
  EAST: ["SOUTHEAST", "NORTHEAST"],
  SOUTHEAST: ["SOUTH", "SOUTHEAST"],
  SOUTHWEST: ["SOUTHWEST", "SOUTH"],
};

/**
 * A port token out at sea, joined by two piers to the coastal corners it
 * serves. Drawn in the sea hex's own box (w x h), center at (w/2, h/2).
 */
function Port({
  resource,
  direction,
  size,
  w,
  h,
}: {
  resource: ResourceCard | null;
  direction: Direction;
  size: number;
  w: number;
  h: number;
}) {
  const corners = PORT_CORNERS[direction];
  if (!corners) return null;
  const [a, b] = corners.map((d) => getNodeDelta(d, w, h));
  // Token sits between the hex center and the shared edge, a little out to sea.
  const tx = ((a[0] + b[0]) / 2) * 0.38;
  const ty = ((a[1] + b[1]) / 2) * 0.38;
  const diameter = size * 0.62;
  const info = resource ? RESOURCE_INFO[resource] : null;
  const pier = (corner: number[]) => {
    // stop just short of the corner so the pier meets, not covers, the spot
    const ex = tx + (corner[0] - tx) * 0.9;
    const ey = ty + (corner[1] - ty) * 0.9;
    return { x1: w / 2 + tx, y1: h / 2 + ty, x2: w / 2 + ex, y2: h / 2 + ey };
  };
  const plank = size * 0.11;
  return (
    <>
      <svg className="port-piers" width={w} height={h} viewBox={`0 0 ${w} ${h}`}>
        {[a, b].map((corner, i) => (
          <g key={i}>
            <line {...pier(corner)} stroke="#4a2e16" strokeWidth={plank + 3} strokeLinecap="round" />
            <line {...pier(corner)} stroke="#b07a45" strokeWidth={plank} strokeLinecap="round" />
            <line
              {...pier(corner)}
              stroke="#7a4e2a"
              strokeWidth={plank}
              strokeDasharray={`1.5 ${Math.max(3, size * 0.07)}`}
            />
          </g>
        ))}
        {[a, b].map((corner, i) => (
          <circle
            key={i}
            cx={w / 2 + corner[0]}
            cy={h / 2 + corner[1]}
            r={size * 0.11}
            fill="none"
            stroke={info ? info.color : "#f5ecd7"}
            strokeWidth={2.5}
            strokeDasharray="3 2"
          />
        ))}
      </svg>
      <div
        className={cn("port", { generic: !info })}
        style={{
          left: w / 2 + tx,
          top: h / 2 + ty,
          width: diameter,
          height: diameter,
          fontSize: diameter * 0.28,
          borderColor: info?.color,
        }}
        title={info ? `2:1 ${info.label} port` : "3:1 port (any resource)"}
      >
        <span className="port-icon">{info ? info.icon : "⚓"}</span>
        <span className="port-ratio">{info ? "2:1" : "3:1"}</span>
      </div>
    </>
  );
}

type TileProps = {
  center: [number, number];
  coordinate: [number, number, number];
  tile: Tile;
  size: number;
  onClick?: React.MouseEventHandler<HTMLDivElement>;
  flashing: boolean;
  /** Its number just came up: it is paying out. */
  producing?: boolean;
};

export default function Tile({
  center,
  coordinate,
  tile,
  size,
  onClick,
  flashing,
  producing = false,
}: TileProps) {
  const w = SQRT3 * size;
  const h = 2 * size;
  const [centerX, centerY] = center;
  const [x, y] = tilePixelVector(coordinate, size, centerX, centerY);

  let contents;
  let resourceTile;
  if (tile.type === "RESOURCE_TILE") {
    contents = <NumberToken number={tile.number} size={size} flashing={flashing} />;
    resourceTile = RESOURCES[tile.resource];
  } else if (tile.type === "DESERT") {
    resourceTile = desertTile;
  } else if (tile.type === "PORT") {
    contents = (
      <Port resource={tile.resource} direction={tile.direction} size={size} w={w} h={h} />
    );
  }

  return (
    <div
      className={cn("tile", `tile-${tile.type.toLowerCase()}`, {
        "robber-target": flashing,
        producing,
        clickable: !!onClick && flashing,
      })}
      style={{
        left: x - w / 2,
        top: y - h / 2,
        width: w,
        height: h,
        backgroundImage: resourceTile ? `url("${resourceTile}")` : undefined,
      }}
      onClick={onClick}
      data-coordinate={`${coordinate}`}
    >
      {contents}
    </div>
  );
}
