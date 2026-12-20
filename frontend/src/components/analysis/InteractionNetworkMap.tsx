import { useMemo, useState } from "react";
import "../../styles/interaction-map.css";
import "../../styles/v3.css";
import { useI18n, type MessageKey } from "../../i18n";
import type { InteractionMap as InteractionMapData, Severity, VerificationStatus } from "../../lib/types";
import { boxRect, layoutNodes, placeTags, tagWidth, type Rect, type TagRequest } from "../../lib/interactionMapLayout";

const SEVERITY_LABEL: Record<Severity, MessageKey> = {
  major: "severity.major",
  moderate: "severity.moderate",
  minor: "severity.minor",
  unknown: "severity.unknown",
};

const VERIFICATION_LABEL: Record<VerificationStatus, MessageKey> = {
  verified: "verify.verified",
  unverified: "verify.unverified",
  conflict: "verify.conflict",
};

const SEVERITIES: Severity[] = ["major", "moderate", "minor", "unknown"];
/** Drawing order: weakest first, so a major line is never hidden under an unknown one. */
const DRAW_RANK: Record<Severity, number> = { unknown: 0, minor: 1, moderate: 2, major: 3 };
/** Only these get a text tag on the line; minor / unknown are told apart by colour, line style and the tooltip. */
const TAGGED: Severity[] = ["major", "moderate"];

function shortLabel(label: string): string {
  const clean = label.trim();
  const chars = Array.from(clean);
  return chars.length > 22 ? `${chars.slice(0, 21).join("")}…` : clean || "—";
}

interface EdgeGeometry {
  edge: InteractionMapData["edges"][number];
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

export function InteractionNetworkMap({ map }: { map: InteractionMapData }) {
  const { t, lang } = useI18n();
  const locale = lang === "bn" ? "bn-BD" : "en-GB";
  const number = useMemo(() => new Intl.NumberFormat(locale), [locale]);

  const [active, setActive] = useState<Record<Severity, boolean>>({ major: true, moderate: true, minor: true, unknown: true });
  const [pinned, setPinned] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const focus = pinned ?? hover;

  const nodeById = useMemo(() => new Map(map.nodes.map((node) => [node.id, node])), [map]);

  // Most connected medicine first, matched before not checked, then by name: the order the ring is filled in.
  const orderedNodes = useMemo(() => {
    const degree = new Map<string, number>();
    for (const edge of map.edges) {
      degree.set(edge.source_node_id, (degree.get(edge.source_node_id) ?? 0) + 1);
      degree.set(edge.target_node_id, (degree.get(edge.target_node_id) ?? 0) + 1);
    }
    return [...map.nodes].sort(
      (a, b) =>
        (degree.get(b.id) ?? 0) - (degree.get(a.id) ?? 0) ||
        (a.state === b.state ? 0 : a.state === "matched" ? -1 : 1) ||
        a.label.localeCompare(b.label),
    );
  }, [map]);

  const layout = useMemo(
    () =>
      layoutNodes(
        orderedNodes.map((node) => ({
          id: node.id,
          text: shortLabel(node.label || t("interactionMap.unknownMedicine")),
          hasDetail: node.state === "not_checked" || node.medication_count > 1,
        })),
      ),
    [orderedNodes, t],
  );

  // Line ends, with a small sideways shift when one pair has several findings.
  const geometry = useMemo<EdgeGeometry[]>(() => {
    const groups = new Map<string, number[]>();
    for (const edge of map.edges) {
      const key = [edge.source_node_id, edge.target_node_id].sort().join(":");
      groups.set(key, [...(groups.get(key) ?? []), edge.finding_id]);
    }
    const out: EdgeGeometry[] = [];
    for (const edge of map.edges) {
      const a = layout.boxes.get(edge.source_node_id);
      const b = layout.boxes.get(edge.target_node_id);
      if (!a || !b) continue;
      const key = [edge.source_node_id, edge.target_node_id].sort().join(":");
      const group = groups.get(key) ?? [edge.finding_id];
      const offset = (group.indexOf(edge.finding_id) - (group.length - 1) / 2) * 12;
      const distance = Math.max(1, Math.hypot(b.cx - a.cx, b.cy - a.cy));
      const ox = (-(b.cy - a.cy) / distance) * offset;
      const oy = ((b.cx - a.cx) / distance) * offset;
      out.push({ edge, x1: a.cx + ox, y1: a.cy + oy, x2: b.cx + ox, y2: b.cy + oy });
    }
    return out;
  }, [map, layout]);

  // Text tags for major / moderate lines, each put where it covers no medicine and no other tag. Computed for all lines
  // (not only the visible ones) so tags do not jump when a filter is switched.
  const tags = useMemo(() => {
    const requests: TagRequest[] = geometry
      .filter((g) => TAGGED.includes(g.edge.severity))
      .sort((p, q) => DRAW_RANK[q.edge.severity] - DRAW_RANK[p.edge.severity] || p.edge.finding_id - q.edge.finding_id)
      .map((g) => ({
        key: g.edge.finding_id,
        x1: g.x1,
        y1: g.y1,
        x2: g.x2,
        y2: g.y2,
        w: tagWidth(t(SEVERITY_LABEL[g.edge.severity])),
      }));
    const obstacles: Rect[] = [...layout.boxes.values()].map(boxRect);
    return placeTags(requests, obstacles);
  }, [geometry, layout, t]);

  const counts = useMemo(() => {
    const c: Record<Severity, number> = { major: 0, moderate: 0, minor: 0, unknown: 0 };
    for (const edge of map.edges) c[edge.severity] += 1;
    return c;
  }, [map]);

  const visible = geometry.filter((g) => active[g.edge.severity]);
  const hiddenCount = map.edges.length - map.edges.filter((e) => active[e.severity]).length;

  const touching = (id: string | null, source: string, target: string) => id !== null && (source === id || target === id);
  const neighbours = useMemo(() => {
    const ids = new Set<string>();
    if (focus === null) return ids;
    for (const g of geometry) {
      if (!active[g.edge.severity]) continue;
      if (g.edge.source_node_id === focus) ids.add(g.edge.target_node_id);
      if (g.edge.target_node_id === focus) ids.add(g.edge.source_node_id);
    }
    return ids;
  }, [geometry, active, focus]);

  const pinnedNode = pinned ? nodeById.get(pinned) : undefined;
  const pinnedCount = pinned
    ? visible.filter((g) => touching(pinned, g.edge.source_node_id, g.edge.target_node_id)).length
    : 0;

  const toggleNode = (id: string) => setPinned((current) => (current === id ? null : id));
  const reset = () => {
    setPinned(null);
    setHover(null);
    setActive({ major: true, moderate: true, minor: true, unknown: true });
  };

  return (
    <section className="card interaction-map" aria-labelledby="interaction-map-title">
      <div className="interaction-map-heading">
        <div>
          <h2 id="interaction-map-title">{t("interactionMap.title")}</h2>
          <p className="muted small">{t("interactionMap.subtitle")}</p>
        </div>
        <span className="interaction-map-count">
          {t("interactionMap.count", {
            medicines: number.format(map.nodes.length),
            findings: number.format(map.edges.length),
          })}
        </span>
      </div>

      <div className="interaction-map-filters" role="group" aria-label={t("interactionMap.severityLegend")}>
        {SEVERITIES.map((severity) => (
          <button
            key={severity}
            type="button"
            className="interaction-map-chip"
            aria-pressed={active[severity]}
            disabled={counts[severity] === 0}
            onClick={() => setActive((current) => ({ ...current, [severity]: !current[severity] }))}
          >
            <span className={`interaction-map-legend-line severity-${severity}`} aria-hidden="true" />
            {t(SEVERITY_LABEL[severity])}
            <span className="interaction-map-chip-count">{number.format(counts[severity])}</span>
          </button>
        ))}
        {(pinned !== null || hiddenCount > 0) && (
          <button type="button" className="interaction-map-reset" onClick={reset}>
            {t("imap.showAll")}
          </button>
        )}
      </div>
      <div className="interaction-map-legend" role="group" aria-label={t("interactionMap.verificationLegend")}>
        {(["verified", "unverified", "conflict"] as VerificationStatus[]).map((status) => (
          <span key={status} className="interaction-map-legend-item">
            <span className={`interaction-map-legend-line verification-${status}`} aria-hidden="true" />
            {t(VERIFICATION_LABEL[status])}
          </span>
        ))}
      </div>
      {hiddenCount > 0 && (
        <p className="muted small interaction-map-hidden" role="status">
          {t("imap.hidden", { count: number.format(hiddenCount) })}
        </p>
      )}

      {orderedNodes.length === 0 ? (
        <p className="muted interaction-map-empty">{t("interactionMap.noMedicines")}</p>
      ) : (
        <>
          {map.edges.length > 0 && <p className="muted small interaction-map-hint">{t("imap.hint")}</p>}
          <p className="interaction-map-sr" aria-live="polite">
            {pinnedNode
              ? t("imap.focusStatus", {
                  name: pinnedNode.label || t("interactionMap.unknownMedicine"),
                  count: number.format(pinnedCount),
                })
              : ""}
          </p>
          <div className="interaction-map-scroll">
            <svg
              className="interaction-map-svg"
              viewBox={`0 0 ${layout.width} ${layout.height}`}
              role="group"
              aria-label={t("interactionMap.graphLabel")}
              onClick={(event) => {
                if (event.target === event.currentTarget) setPinned(null);
              }}
            >
              {/* 1. lines: weakest first so a major line is on top */}
              {[...visible]
                .sort((p, q) => DRAW_RANK[p.edge.severity] - DRAW_RANK[q.edge.severity] || p.edge.finding_id - q.edge.finding_id)
                .map(({ edge, x1, y1, x2, y2 }) => {
                  const a = nodeById.get(edge.source_node_id);
                  const b = nodeById.get(edge.target_node_id);
                  if (!a || !b) return null;
                  const label = t("interactionMap.edgeLabel", {
                    from: a.label,
                    to: b.label,
                    id: number.format(edge.finding_id),
                    severity: t(SEVERITY_LABEL[edge.severity]),
                    verification: t(VERIFICATION_LABEL[edge.verification_status]),
                    count: number.format(edge.evidence_count),
                  });
                  const dim = focus !== null && !touching(focus, edge.source_node_id, edge.target_node_id);
                  return (
                    <g
                      key={edge.finding_id}
                      className={`interaction-map-edge severity-${edge.severity} verification-${edge.verification_status}${dim ? " is-dim" : ""}`}
                    >
                      <a href={`#finding-${edge.finding_id}`} aria-label={label}>
                        <title>{label}</title>
                        <line className="interaction-map-edge-hit" x1={x1} y1={y1} x2={x2} y2={y2} />
                        <line className="interaction-map-edge-line" x1={x1} y1={y1} x2={x2} y2={y2} />
                      </a>
                    </g>
                  );
                })}

              {/* 2. medicines (above the lines) */}
              {orderedNodes.map((node) => {
                const box = layout.boxes.get(node.id);
                if (!box) return null;
                const label = node.label || t("interactionMap.unknownMedicine");
                const duplicate = node.state === "matched" && node.medication_count > 1;
                const detail =
                  node.state === "not_checked"
                    ? t("interactionMap.notChecked")
                    : duplicate
                      ? t("interactionMap.duplicateMedicines", { count: number.format(node.medication_count) })
                      : null;
                const dim = focus !== null && node.id !== focus && !neighbours.has(node.id);
                const x = box.cx - box.w / 2;
                const y = box.cy - box.h / 2;
                return (
                  <g
                    key={node.id}
                    className={`interaction-map-node state-${node.state}${dim ? " is-dim" : ""}${pinned === node.id ? " is-pinned" : ""}`}
                    role="button"
                    tabIndex={0}
                    aria-pressed={pinned === node.id}
                    aria-label={t("imap.nodeAction", { name: label })}
                    onClick={() => toggleNode(node.id)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        toggleNode(node.id);
                      }
                    }}
                    onMouseEnter={() => setHover(node.id)}
                    onMouseLeave={() => setHover(null)}
                  >
                    <title>{label}</title>
                    <rect className="interaction-map-node-box" x={x} y={y} width={box.w} height={box.h} rx="14" />
                    <text
                      className="interaction-map-node-label"
                      x={box.cx}
                      y={detail ? box.cy - 6 : box.cy}
                      textAnchor="middle"
                      dominantBaseline="central"
                    >
                      {shortLabel(label)}
                    </text>
                    {detail && (
                      <text className="interaction-map-node-detail" x={box.cx} y={box.cy + 15} textAnchor="middle" dominantBaseline="central">
                        {detail}
                      </text>
                    )}
                    {duplicate && (
                      <g className="interaction-map-node-dup">
                        <title>{detail ?? ""}</title>
                        <rect x={x + box.w - 36} y={y - 10} width="44" height="20" rx="6" />
                        <text x={x + box.w - 14} y={y + 4} textAnchor="middle">{`×${number.format(node.medication_count)}`}</text>
                      </g>
                    )}
                  </g>
                );
              })}

              {/* 3. text tags on major / moderate lines (above everything, never on a medicine) */}
              {visible.map(({ edge }) => {
                const spot = tags.get(edge.finding_id);
                if (!spot) return null;
                const text = t(SEVERITY_LABEL[edge.severity]);
                const w = tagWidth(text);
                const dim = focus !== null && !touching(focus, edge.source_node_id, edge.target_node_id);
                return (
                  <g
                    key={`tag-${edge.finding_id}`}
                    className={`interaction-map-edge interaction-map-tag severity-${edge.severity} verification-${edge.verification_status}${dim ? " is-dim" : ""}`}
                    aria-hidden="true"
                  >
                    <a href={`#finding-${edge.finding_id}`} tabIndex={-1}>
                      <rect x={spot.x - w / 2} y={spot.y - 11} width={w} height="22" rx="11" />
                      <text x={spot.x} y={spot.y} textAnchor="middle" dominantBaseline="central">
                        {text}
                      </text>
                    </a>
                  </g>
                );
              })}
            </svg>
          </div>
        </>
      )}

      <p className="muted small interaction-map-safety" role="note">{t("interactionMap.safetyNote")}</p>
    </section>
  );
}