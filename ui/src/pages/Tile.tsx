import cn from "classnames";

import "./Tile.scss";
import brickTile from "../assets/tile_brick.svg";
import desertTile from "../assets/tile_desert.svg";
import grainTile from "../assets/tile_wheat.svg";
import lumberTile from "../assets/tile_wood.svg";
import oreTile from "../assets/tile_ore.svg";
import woolTile from "../assets/tile_sheep.svg";
import { SQRT3, tilePixelVector } from "../utils/coordinates";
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

const calculatePortPosition = (
  direction: Direction,
  size: number
): { x: number; y: number } => {
  let x = 0;
  let y = 0;
  if (direction.includes("SOUTH")) {
    y += size / 3;
  } else if (direction.includes("NORTH")) {
    y -= size / 3;
  }
  if (direction.includes("WEST")) {
    x -= size / 4;
    if (direction === "WEST") {
      x = -size / 3;
    }
  } else if (direction.includes("EAST")) {
    x += size / 4;
    if (direction === "EAST") {
      x = size / 3;
    }
  }
  return { x, y };
};

function Port({
  resource,
  size,
  style,
}: {
  resource: ResourceCard | null;
  size: number;
  style: Partial<React.CSSProperties>;
}) {
  const diameter = size * 0.72;
  const info = resource ? RESOURCE_INFO[resource] : null;
  return (
    <div
      className={cn("port", { generic: !info })}
      style={{
        ...style,
        width: diameter,
        height: diameter,
        fontSize: diameter * 0.26,
        borderColor: info?.color,
      }}
      title={info ? `2:1 ${info.label} port` : "3:1 port"}
    >
      <span className="port-icon">{info ? info.icon : "⚓"}</span>
      <span className="port-ratio">{info ? "2:1" : "3:1"}</span>
    </div>
  );
}

type TileProps = {
  center: [number, number];
  coordinate: [number, number, number];
  tile: Tile;
  size: number;
  onClick?: React.MouseEventHandler<HTMLDivElement>;
  flashing: boolean;
};

export default function Tile({
  center,
  coordinate,
  tile,
  size,
  onClick,
  flashing,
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
    const { x, y } = calculatePortPosition(tile.direction, size);
    contents = (
      <Port resource={tile.resource} size={size} style={{ left: x, top: y }} />
    );
  }

  return (
    <div
      className={cn("tile", `tile-${tile.type.toLowerCase()}`, {
        "robber-target": flashing,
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
    >
      {contents}
    </div>
  );
}
