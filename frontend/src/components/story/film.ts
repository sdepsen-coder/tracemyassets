/**
 * The scroll film's timeline. Everything is measured in "units" of scroll:
 * the pinned stage is TOTAL_UNITS units long, and one unit is a fixed share
 * of the viewport height (see ScrollFilm.module.css, --unit).
 *
 * The film itself is a spliced 24 fps sequence (see docs in ScrollFilm.tsx):
 *   0-14    glass cube at rest
 *   14-30   the cube opens into layers
 *   30-94   layers with the fingerprint (the invisible watermark)
 *   94-132  the artworks separate into framed copies
 *   132-200 flight along the light road through the web
 *   200-224 floating copies carrying the fingerprint
 *   224-260 the wordmark ring, "Make the invisible visible."
 */

export const FRAME_COUNT = 261;
export const MOBILE_FRAME_COUNT = 131; // every second frame, square crop

/** [unit, frame] pairs. Scenes with text get more scroll than transitions. */
export const FRAME_MAP: ReadonlyArray<readonly [number, number]> = [
  [0, 0],
  [0.9, 14],
  [1.4, 30],
  [3.0, 94],
  [4.3, 132],
  [5.9, 200],
  [7.0, 224],
  [8.0, 260],
  [8.6, 260],
];

export const TOTAL_UNITS = 8.6;

export type SceneTiming = {
  /** Units where the lines start and finish coming in; null = on load. */
  enter: readonly [number, number] | null;
  /** Units where the lines start and finish leaving; null = they stay. */
  exit: readonly [number, number] | null;
};

/** Each scene holds still for a while between coming in and leaving. */
export const SCENE_TIMING: readonly SceneTiming[] = [
  { enter: null, exit: [0.4, 0.85] },
  { enter: [1.45, 1.9], exit: [2.7, 3.0] },
  { enter: [3.05, 3.4], exit: [3.95, 4.25] },
  { enter: [4.35, 4.75], exit: [5.5, 5.8] },
  { enter: [5.9, 6.25], exit: [6.75, 7.0] },
  { enter: [7.55, 7.95], exit: null },
];

/** Where the cube sits in the source frame (fractions of width and height). */
/**
 * The film cube in frame 0, fitted from its corners (1920x1080 source
 * pixels, see tma cube_pose.py notes in the commit): where its centre
 * projects, the camera's focal length, its edge length at that depth, and
 * its rotation as a CSS matrix3d. The live cube uses exactly this, with
 * face textures cut from the same frame, so the two line up at hand-over.
 */
export const CUBE_FIT = {
  centre: [952.0, 515.1] as const,
  principal: [960, 540] as const,
  focal: 2300,
  edge: 586.3,
  matrix3d: [
    0.91754, -0.06285, 0.39263, 0, -0.03953, 0.96812, 0.24735, 0,
    -0.39566, -0.24247, 0.88581, 0, 0, 0, 0, 1,
  ],
};
/** Front and back share a texture, as do right and left: it repeats every 180 degrees. */
export const CUBE_PERIOD = 180;
/** The mobile frames are a 1080 px square cut from x = 420..1500. */
export const MOBILE_CROP = { x0: 420, w: 1080 };

export function frameAt(units: number): number {
  const map = FRAME_MAP;
  if (units <= map[0][0]) return map[0][1];
  for (let i = 1; i < map.length; i++) {
    const [u1, f1] = map[i];
    const [u0, f0] = map[i - 1];
    if (units <= u1) {
      const t = u1 === u0 ? 1 : (units - u0) / (u1 - u0);
      return f0 + (f1 - f0) * t;
    }
  }
  return map[map.length - 1][1];
}

export const clamp01 = (v: number) => (v < 0 ? 0 : v > 1 ? 1 : v);
export const smoothstep = (a: number, b: number, v: number) => {
  const t = clamp01((v - a) / (b - a));
  return t * t * (3 - 2 * t);
};
export const easeOutQuart = (t: number) => 1 - Math.pow(1 - t, 4);
export const easeInCubic = (t: number) => t * t * t;

/**
 * Loading order: the opening frames first, then the whole film coarse to
 * fine, so any scroll position has a near frame early on.
 */
export function loadOrder(count: number, head: number): number[] {
  const seen = new Set<number>();
  const order: number[] = [];
  const push = (i: number) => {
    if (i >= 0 && i < count && !seen.has(i)) {
      seen.add(i);
      order.push(i);
    }
  };
  for (let i = 0; i < head; i++) push(i);
  for (const step of [16, 8, 4, 2, 1]) {
    for (let i = 0; i < count; i += step) push(i);
  }
  push(count - 1);
  return order;
}
