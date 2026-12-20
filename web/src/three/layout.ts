import type { Floor } from "../api";

export interface PlacedFloor {
  floor: Floor;
  /** Base elevation used for drawing (metres). */
  y: number;
  height: number;
  /** Order from the bottom, 0 = lowest. */
  order: number;
  outline: [number, number][];
}

const DEFAULT_OUTLINE: [number, number][] = [
  [-12, -8.5],
  [12, -8.5],
  [12, 8.5],
  [-12, 8.5],
];

/** Fill gaps (missing elevations/heights/outlines) so every floor can be drawn. Never changes stored data. */
export function placeFloors(floors: Floor[]): PlacedFloor[] {
  const sorted = [...floors].sort((a, b) => a.level_index - b.level_index);
  const out: PlacedFloor[] = [];
  let lastOutline =
    sorted.find((f) => f.outline && f.outline.length >= 3)?.outline ??
    DEFAULT_OUTLINE;
  let cursor = 0;
  const groundIdx = sorted.findIndex((f) => f.kind === "ground");
  // Floors below ground without elevations stack downward from 0.
  if (
    groundIdx > 0 &&
    sorted.slice(0, groundIdx).some((f) => f.elevation_m == null)
  ) {
    cursor = -sorted
      .slice(0, groundIdx)
      .reduce((s, f) => s + (f.height_m ?? 3.5), 0);
  }
  sorted.forEach((f, i) => {
    const height =
      f.height_m && f.height_m > 0.3 ? f.height_m : f.kind === "roof" ? 3 : 3.2;
    const y = f.elevation_m ?? cursor;
    if (f.outline && f.outline.length >= 3) lastOutline = f.outline;
    out.push({
      floor: f,
      y,
      height,
      order: i,
      outline: (f.outline && f.outline.length >= 3
        ? f.outline
        : lastOutline) as [number, number][],
    });
    cursor = y + height;
  });
  return out;
}

export function explodeGap(placed: PlacedFloor[]) {
  const avg =
    placed.reduce((s, p) => s + p.height, 0) / Math.max(placed.length, 1);
  return Math.max(1.6, avg * 0.9);
}
