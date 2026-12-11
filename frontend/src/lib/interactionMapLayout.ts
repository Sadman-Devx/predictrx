// Pure geometry for the interaction map (no React, no DOM): a ring layout and a collision-free place for edge tags.
// Kept out of the component so it can be unit-tested and the component stays about drawing.

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface NodeSpec {
  id: string;
  /** The text that will be drawn in the node (already shortened). */
  text: string;
  /** True when the node shows a second line (not checked / entered more than once). */
  hasDetail: boolean;
}

export interface NodeBox {
  id: string;
  cx: number;
  cy: number;
  w: number;
  h: number;
}

export interface Layout {
  boxes: Map<string, NodeBox>;
  width: number;
  height: number;
}

const MIN_W = 104;
const MAX_W = 200;
const PAD_X = 32;
const CHAR_W = 8.6;
const H_PLAIN = 40;
const H_DETAIL = 58;
const GAP = 26;
const MARGIN = 30;
const MIN_CANVAS_W = 360;
const MIN_CANVAS_H = 200;
const RING_SQUASH = 0.82; // the ring is a little flatter than a circle: wide pills need less height

export const TAG_H = 22;
const TAG_POSITIONS = [0.5, 0.4, 0.6, 0.32, 0.68, 0.24, 0.76];

export function nodeWidth(text: string): number {
  const chars = Array.from(text).length;
  return Math.min(MAX_W, Math.max(MIN_W, Math.round(chars * CHAR_W + PAD_X)));
}

export function tagWidth(text: string): number {
  return Math.max(46, Math.round(Array.from(text).length * 7.6 + 18));
}

/** True when the gap between two rectangles is smaller than `pad` (touching or overlapping included). */
export function rectsOverlap(a: Rect, b: Rect, pad = 0): boolean {
  return a.x < b.x + b.w + pad && b.x < a.x + a.w + pad && a.y < b.y + b.h + pad && b.y < a.y + a.h + pad;
}

export function boxRect(box: NodeBox): Rect {
  return { x: box.cx - box.w / 2, y: box.cy - box.h / 2, w: box.w, h: box.h };
}

/** Puts the nodes on a ring (two nodes side by side, one node alone) and grows the ring until no two nodes touch. */
export function layoutNodes(specs: NodeSpec[]): Layout {
  const n = specs.length;
  if (n === 0) return { boxes: new Map(), width: 0, height: 0 };

  const items = specs.map((s) => ({ id: s.id, w: nodeWidth(s.text), h: s.hasDetail ? H_DETAIL : H_PLAIN }));
  const centres: Array<{ x: number; y: number }> = [];

  if (n === 1) {
    centres.push({ x: 0, y: 0 });
  } else if (n === 2) {
    const dx = ((items[0]?.w ?? MIN_W) + (items[1]?.w ?? MIN_W)) / 2 + GAP * 3;
    centres.push({ x: -dx / 2, y: 0 }, { x: dx / 2, y: 0 });
  } else {
    let radius = 80;
    for (let attempt = 0; attempt < 120; attempt += 1) {
      centres.length = 0;
      for (let i = 0; i < n; i += 1) {
        const angle = -Math.PI / 2 + (2 * Math.PI * i) / n;
        centres.push({ x: radius * Math.cos(angle), y: radius * RING_SQUASH * Math.sin(angle) });
      }
      let clash = false;
      for (let i = 0; i < n && !clash; i += 1) {
        for (let j = i + 1; j < n; j += 1) {
          const a = items[i];
          const b = items[j];
          const ca = centres[i];
          const cb = centres[j];
          if (!a || !b || !ca || !cb) continue;
          const ra: Rect = { x: ca.x - a.w / 2, y: ca.y - a.h / 2, w: a.w, h: a.h };
          const rb: Rect = { x: cb.x - b.w / 2, y: cb.y - b.h / 2, w: b.w, h: b.h };
          if (rectsOverlap(ra, rb, GAP)) {
            clash = true;
            break;
          }
        }
      }
      if (!clash) break;
      radius *= 1.06;
    }
  }

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  items.forEach((it, i) => {
    const c = centres[i];
    if (!c) return;
    minX = Math.min(minX, c.x - it.w / 2);
    maxX = Math.max(maxX, c.x + it.w / 2);
    minY = Math.min(minY, c.y - it.h / 2);
    maxY = Math.max(maxY, c.y + it.h / 2);
  });
  const width = Math.max(MIN_CANVAS_W, maxX - minX + MARGIN * 2);
  const height = Math.max(MIN_CANVAS_H, maxY - minY + MARGIN * 2);
  const shiftX = (width - (maxX - minX)) / 2 - minX;
  const shiftY = (height - (maxY - minY)) / 2 - minY;

  const boxes = new Map<string, NodeBox>();
  items.forEach((it, i) => {
    const c = centres[i];
    if (c) boxes.set(it.id, { id: it.id, cx: c.x + shiftX, cy: c.y + shiftY, w: it.w, h: it.h });
  });
  return { boxes, width, height };
}

export interface TagRequest {
  key: number;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  /** Width of the tag in px. */
  w: number;
}

/** For each request, the first point along its line where the tag touches no node and no earlier tag. No point = no tag. */
export function placeTags(requests: TagRequest[], obstacles: Rect[]): Map<number, { x: number; y: number }> {
  const placed: Rect[] = [];
  const out = new Map<number, { x: number; y: number }>();
  for (const r of requests) {
    for (const t of TAG_POSITIONS) {
      const x = r.x1 + (r.x2 - r.x1) * t;
      const y = r.y1 + (r.y2 - r.y1) * t;
      const rect: Rect = { x: x - r.w / 2, y: y - TAG_H / 2, w: r.w, h: TAG_H };
      if (obstacles.some((o) => rectsOverlap(rect, o, 4)) || placed.some((p) => rectsOverlap(rect, p, 4))) continue;
      placed.push(rect);
      out.set(r.key, { x, y });
      break;
    }
  }
  return out;
}