import { useI18n, type MessageKey } from "../../i18n";
import type { FamilyTimelinePoint } from "../../lib/family";
import type { Severity } from "../../lib/types";
import "../../styles/v3.css";

const W = 480;
const H = 70;
const PAD = 16;
const Y: Record<Severity, number> = { major: 12, moderate: 27, minor: 43, unknown: 58 };
const LABEL: Record<Severity, MessageKey> = {
  major: "severity.major",
  moderate: "severity.moderate",
  minor: "severity.minor",
  unknown: "severity.unknown",
};

/** One mark per level, by SHAPE as well as colour (never colour alone). Drawn around (0,0). */
function Mark({ level }: { level: Severity }) {
  switch (level) {
    case "major":
      return <path d="M0 -7 7 6h-14z" />;
    case "moderate":
      return <path d="M0 -7 7 0 0 7 -7 0z" />;
    case "minor":
      return <circle r="6" />;
    default:
      return <rect x="-5.5" y="-5.5" width="11" height="11" rx="1.5" fill="none" strokeWidth="2" />;
  }
}

function dayText(date: string, locale: string): string {
  // `date` is already a calendar day in the member's own time zone: format it as that day, whatever this device's zone is.
  const d = new Date(`${date}T00:00:00Z`);
  if (!date || Number.isNaN(d.getTime())) return date || "—";
  try {
    return new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "UTC" }).format(d);
  } catch {
    return date;
  }
}

/**
 * A sparkline of the patient's finished analyses (oldest on the left). A mark's height and shape show its level;
 * hover or keyboard focus shows the day and the level. No medicine names, no finding text.
 */
export function FamilyTimelineStrip({ points }: { points: FamilyTimelinePoint[] }) {
  const { t, lang } = useI18n();
  const locale = lang === "bn" ? "bn-BD" : "en-GB";
  const ordered = [...points].reverse(); // the server sends newest first
  const n = ordered.length;
  const x = (i: number) => (n === 1 ? W / 2 : PAD + (i * (W - 2 * PAD)) / (n - 1));
  const line = ordered.map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)} ${Y[p.level]}`).join(" ");

  return (
    <svg className="fam-spark" viewBox={`0 0 ${W} ${H}`} role="group" aria-label={t("family.timeline.aria", { n })}>
      {n > 1 && <path className="fam-spark-line" d={line} />}
      {ordered.map((p, i) => {
        const text = t("family.timeline.point", { date: dayText(p.date, locale), level: t(LABEL[p.level]) });
        const cx = x(i);
        const anchor = cx > W - 110 ? "end" : cx < 110 ? "start" : "middle";
        return (
          <g
            key={`${p.occurred_at ?? p.date}-${i}`}
            className={`fam-spark-point fam-spark-${p.level}`}
            transform={`translate(${cx.toFixed(1)} ${Y[p.level]})`}
            tabIndex={0}
            role="img"
            aria-label={text}
          >
            <title>{text}</title>
            <circle className="fam-spark-hit" r="12" />
            <Mark level={p.level} />
            <text className="fam-spark-tip" y={Y[p.level] > 30 ? -14 : 24} textAnchor={anchor}>{text}</text>
          </g>
        );
      })}
    </svg>
  );
}
