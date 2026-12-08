import {
  SQRT3,
  tilePixelVector,
  type CubeCoordinate,
} from "../utils/coordinates";

type RobberProps = {
  center: [number, number];
  size: number;
  coordinate: CubeCoordinate;
};

export default function Robber({ center, size, coordinate }: RobberProps) {
  const [centerX, centerY] = center;
  const w = SQRT3 * size;
  const [tileX, tileY] = tilePixelVector(coordinate, size, centerX, centerY);
  const height = size * 0.75;
  const x = tileX - w / 2 + w * 0.2;
  const y = tileY;

  return (
    <svg
      className="robber"
      viewBox="0 0 24 36"
      style={{
        left: x,
        top: y,
        height,
        width: height * (24 / 36),
      }}
    >
      <title>Robber</title>
      <ellipse cx="12" cy="34" rx="10" ry="2.2" fill="#000" opacity=".3" />
      <path
        d="M4 34 C4 26 6 22 8.5 19.5 C6 18 5 15.5 5 13 C5 9 8 6.5 12 6.5 C16 6.5 19 9 19 13 C19 15.5 18 18 15.5 19.5 C18 22 20 26 20 34 Z"
        fill="#3b3f46"
        stroke="#16181c"
        strokeWidth="1.6"
      />
      <circle cx="12" cy="5" r="4.2" fill="#3b3f46" stroke="#16181c" strokeWidth="1.6" />
      <ellipse cx="10" cy="12" rx="2" ry="3" fill="#fff" opacity=".18" />
    </svg>
  );
}
