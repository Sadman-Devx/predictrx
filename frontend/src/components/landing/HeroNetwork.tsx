/**
 * Decorative background for the public home page hero: a drawing of medicines (dots) joined by
 * possible-interaction links (lines), the same idea as the Interaction Map inside the app.
 * Pure SVG, no image file, no data, no meaning: it never shows a severity. Hidden from assistive tech.
 * Colours come from tokens.css, so it follows the theme. Positions are fixed on purpose (no randomness).
 */

type Point = readonly [number, number];

const NODES: readonly Point[] = [
  [640, 90], [760, 60], [880, 120], [1010, 70], [1120, 140],
  [700, 200], [820, 230], [950, 190], [1060, 250], [1150, 330],
  [600, 300], [730, 340], [860, 360], [990, 320], [1090, 420],
  [650, 440], [790, 460], [920, 450], [1030, 490], [1160, 480],
  [480, 150], [520, 380], [400, 260], [330, 420], [300, 110],
];

const EDGES: readonly (readonly [number, number])[] = [
  [0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [1, 6], [2, 6], [2, 7], [3, 7],
  [7, 8], [4, 8], [6, 7], [5, 10], [6, 11], [6, 12], [7, 13], [8, 13], [8, 9],
  [10, 11], [11, 12], [12, 13], [13, 14], [12, 17], [11, 16], [10, 15], [15, 16],
  [16, 17], [17, 18], [14, 18], [14, 9], [18, 19], [9, 19],
  [20, 0], [20, 5], [20, 22], [22, 10], [22, 21], [21, 10], [21, 15], [23, 21], [24, 20], [24, 22],
];

/** Dots drawn larger. */
const HUBS: ReadonlySet<number> = new Set([6, 7, 11, 12]);
/** Dots that breathe slowly (only when the person has not asked for reduced motion), with their start delay. */
const PULSE: Readonly<Record<number, string>> = { 2: "0s", 6: "1.2s", 13: "2.4s", 16: "3.6s" };

export function HeroNetwork() {
  return (
    <svg
      className="lp-net"
      viewBox="0 0 1200 520"
      preserveAspectRatio="xMaxYMid slice"
      aria-hidden="true"
      focusable="false"
    >
      <g className="lp-net-edges">
        {EDGES.map(([a, b]) => {
          const p = NODES[a];
          const q = NODES[b];
          if (!p || !q) return null;
          return <line key={`${a}-${b}`} x1={p[0]} y1={p[1]} x2={q[0]} y2={q[1]} />;
        })}
      </g>
      <g className="lp-net-nodes">
        {NODES.map(([x, y], i) => {
          const delay = PULSE[i];
          return (
            <circle
              key={i}
              cx={x}
              cy={y}
              r={HUBS.has(i) ? 8 : 4.5}
              className={[HUBS.has(i) ? "is-hub" : "", delay ? "is-pulse" : ""].join(" ").trim() || undefined}
              style={delay ? { animationDelay: delay } : undefined}
            />
          );
        })}
      </g>
    </svg>
  );
}
