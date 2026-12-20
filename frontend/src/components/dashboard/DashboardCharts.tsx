import "../../styles/dashboard-charts.css";
import { useI18n } from "../../i18n";
import { SEVERITIES } from "../../lib/results";
import type { DashboardSummary } from "../../lib/types";
import { SeverityBadge } from "../ui/SeverityBadge";

interface Props {
  summary: Pick<DashboardSummary, "trend_days" | "analysis_trend" | "severity_distribution">;
}

/* Trend chart geometry, in viewBox units. The SVG stretches to the card width; bars keep their relative spacing. */
const W = 300;
const H = 80;
const GAP = 2;
const MIN_BAR = 1.5; // a zero day still shows a faint baseline tick so the 30-day rhythm stays readable

function parseDay(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

/**
 * Doctor dashboard charts: analyses per day (last N days) and findings by severity in the same window.
 * Custom SVG/CSS, no chart library. Colour is never the only signal: the severity bar has a legend with a shape badge,
 * a word and a count, and each trend bar has a tooltip and the whole chart has a text summary for screen readers.
 */
export function DashboardCharts({ summary }: Props) {
  const { t, lang } = useI18n();
  const locale = lang === "bn" ? "bn-BD" : "en-GB";
  const number = new Intl.NumberFormat(locale);
  const shortDate = new Intl.DateTimeFormat(locale, { day: "numeric", month: "short" });

  const days = summary.trend_days;
  const points = summary.analysis_trend;
  const total = points.reduce((sum, p) => sum + p.count, 0);
  const peak = points.reduce((max, p) => Math.max(max, p.count), 0);
  const barWidth = points.length > 0 ? (W - GAP * (points.length - 1)) / points.length : 0;

  const sev = summary.severity_distribution;
  const sevTotal = SEVERITIES.reduce((sum, s) => sum + sev[s], 0);
  const visibleSev = SEVERITIES.filter((s) => sev[s] > 0);
  const pct = (n: number) => (sevTotal > 0 ? Math.round((n / sevTotal) * 100) : 0);

  return (
    <div className="dashboard-charts" aria-label={t("dashboard.charts.label")}>
      <section className="card dashboard-chart" aria-labelledby="dashboard-trend-title">
        <header className="dashboard-chart-head">
          <h2 id="dashboard-trend-title">{t("dashboard.trend.title", { days: number.format(days) })}</h2>
          {total > 0 && (
            <p className="muted small">
              {t("dashboard.trend.total", { n: number.format(total) })} ·{" "}
              {t("dashboard.trend.peak", { n: number.format(peak) })}
            </p>
          )}
        </header>

        {total === 0 ? (
          <p className="muted dashboard-empty">{t("dashboard.trend.empty")}</p>
        ) : (
          <>
            <svg
              className="dashboard-trend"
              viewBox={`0 0 ${W} ${H}`}
              preserveAspectRatio="none"
              role="img"
              aria-label={t("dashboard.trend.aria", {
                days: number.format(days),
                total: number.format(total),
                peak: number.format(peak),
              })}
            >
              <line className="dashboard-trend-axis" x1="0" y1={H - 0.5} x2={W} y2={H - 0.5} />
              {points.map((p, i) => {
                const h = p.count > 0 ? Math.max((p.count / peak) * (H - 4), 3) : MIN_BAR;
                const x = i * (barWidth + GAP);
                return (
                  <rect
                    key={p.date}
                    className={p.count > 0 ? "dashboard-trend-bar" : "dashboard-trend-bar is-zero"}
                    x={x}
                    y={H - h}
                    width={barWidth}
                    height={h}
                    rx={Math.min(1.5, barWidth / 2)}
                  >
                    <title>
                      {t("dashboard.trend.point", {
                        date: shortDate.format(parseDay(p.date)),
                        n: number.format(p.count),
                      })}
                    </title>
                  </rect>
                );
              })}
            </svg>
            <div className="dashboard-trend-labels muted small" aria-hidden="true">
              <span>{points.length > 0 ? shortDate.format(parseDay(points[0].date)) : ""}</span>
              <span>{t("dashboard.trend.today")}</span>
            </div>
          </>
        )}
      </section>

      <section className="card dashboard-chart" aria-labelledby="dashboard-sevdist-title">
        <header className="dashboard-chart-head">
          <h2 id="dashboard-sevdist-title">{t("dashboard.sevdist.title", { days: number.format(days) })}</h2>
          <p className="muted small">{t("dashboard.sevdist.hint")}</p>
        </header>

        {sevTotal === 0 ? (
          <p className="muted dashboard-empty">{t("dashboard.sevdist.empty")}</p>
        ) : (
          <>
            <div
              className="dashboard-sevbar"
              role="img"
              aria-label={
                t("dashboard.sevdist.aria") +
                ": " +
                visibleSev.map((s) => `${t(`severity.${s}`)} ${number.format(sev[s])} (${number.format(pct(sev[s]))}%)`).join(", ")
              }
            >
              {visibleSev.map((s) => (
                <span
                  key={s}
                  className={`dashboard-sevbar-seg seg-${s}`}
                  style={{ flexGrow: sev[s] }}
                  title={`${t(`severity.${s}`)}: ${number.format(sev[s])} (${number.format(pct(sev[s]))}%)`}
                />
              ))}
            </div>
            <ul className="dashboard-sevlegend">
              {visibleSev.map((s) => (
                <li key={s}>
                  <SeverityBadge severity={s} />
                  <strong>{number.format(sev[s])}</strong>
                  <span className="muted small">{number.format(pct(sev[s]))}%</span>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </div>
  );
}
