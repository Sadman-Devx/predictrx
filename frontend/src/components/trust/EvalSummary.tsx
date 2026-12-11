import { useEffect, useState } from "react";
import "../../styles/trust-eval.css";
import { useI18n, type MessageKey } from "../../i18n";
import { ci, pct, type EvalRate } from "../../lib/evaluation";
import { getPublicEvalSummary, type PublicEvalBlock, type PublicEvalSummary } from "../../lib/evalSummary";
import { formatWhen } from "../../lib/format";

type LoadState = "loading" | "ready" | "unavailable";

/** 0–100% scale in viewBox units; a little padding so the end caps at 0% or 100% are not clipped. */
const CI_W = 100;
const CI_PAD = 3;
const CI_H = 18;
const toX = (fraction: number) => CI_PAD + Math.min(Math.max(fraction, 0), 1) * (CI_W - 2 * CI_PAD);

/**
 * One row's interval as a small error bar: the dark mark is the measured value, the line is the 95% Wilson interval.
 * Drawn only when both the value and the interval exist; otherwise the cell says "n/a" (never a guessed bar).
 */
function CiBar({ label, rate }: { label: string; rate: EvalRate }) {
  const { t } = useI18n();
  if (rate.value === null || !rate.ci95) return <span className="muted small">{t("trust.eval.na")}</span>;
  const [lo, hi] = rate.ci95;
  const x1 = toX(lo);
  const x2 = toX(hi);
  const cx = toX(rate.value);
  const mid = CI_H / 2;
  return (
    <svg
      className="trust-ci"
      viewBox={`0 0 ${CI_W} ${CI_H}`}
      preserveAspectRatio="none"
      role="img"
      aria-label={t("trust.eval.chart.aria", { label, value: pct(rate.value), range: ci(rate) })}
    >
      <line className="trust-ci-track" x1={toX(0)} y1={mid} x2={toX(1)} y2={mid} />
      <line className="trust-ci-tick" x1={toX(0.5)} y1={mid - 3} x2={toX(0.5)} y2={mid + 3} />
      <line className="trust-ci-range" x1={x1} y1={mid} x2={x2} y2={mid} />
      <line className="trust-ci-cap" x1={x1} y1={mid - 4} x2={x1} y2={mid + 4} />
      <line className="trust-ci-cap" x1={x2} y1={mid - 4} x2={x2} y2={mid + 4} />
      <line className="trust-ci-dot" x1={cx} y1={mid - 6} x2={cx} y2={mid + 6} />
    </svg>
  );
}

function RateRow({ label, rate }: { label: MessageKey; rate: EvalRate | null }) {
  const { t } = useI18n();
  if (!rate) return null;
  const range = ci(rate);
  return (
    <tr>
      <th scope="row">{t(label)}</th>
      <td>{rate.value === null ? t("trust.eval.na") : pct(rate.value)}</td>
      <td>{rate.k}/{rate.n}</td>
      <td>{range || t("trust.eval.na")}</td>
      <td className="trust-ci-cell"><CiBar label={t(label)} rate={rate} /></td>
    </tr>
  );
}

function Block({ title, note, block }: { title: MessageKey; note?: MessageKey; block: PublicEvalBlock }) {
  const { t, lang } = useI18n();
  const finished = formatWhen(block.finished_at, lang);
  const meta = [
    block.n_cases !== null ? t("trust.eval.cases", { n: block.n_cases }) : "",
    finished ? t("trust.eval.finished", { when: finished }) : "",
  ].filter(Boolean);

  return (
    <div className="trust-eval-block">
      <h3>{t(title)}</h3>
      {note && <p className="muted small">{t(note)}</p>}
      {meta.length > 0 && <p className="muted small">{meta.join(" · ")}</p>}

      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">{t("trust.eval.col.measure")}</th>
              <th scope="col">{t("trust.eval.col.result")}</th>
              <th scope="col">{t("trust.eval.col.kn")}</th>
              <th scope="col">{t("trust.eval.col.ci")}</th>
              <th scope="col" className="trust-ci-cell">
                {t("trust.eval.col.chart")}
                <span className="trust-ci-scale muted small" aria-hidden="true"><span>0%</span><span>50%</span><span>100%</span></span>
              </th>
            </tr>
          </thead>
          <tbody>
            <RateRow label="trust.eval.metric.recall" rate={block.recall} />
            {block.precision_measurable === false ? (
              <tr>
                <th scope="row">{t("trust.eval.metric.precision")}</th>
                <td colSpan={4}>{t("trust.eval.precision.na")}</td>
              </tr>
            ) : (
              <RateRow label="trust.eval.metric.precision" rate={block.precision} />
            )}
            <RateRow label="trust.eval.metric.severity" rate={block.severity_agreement} />
            <RateRow label="trust.eval.metric.major" rate={block.major_not_called_major} />
            <RateRow label="trust.eval.metric.guardrail" rate={block.guardrail_pass} />
          </tbody>
        </table>
      </div>
      <p className="muted small">{t("trust.eval.chart.hint")}</p>

      {block.caveats.length > 0 && (
        <>
          <h4>{t("trust.eval.caveats")}</h4>
          <ul className="trust-list">
            {block.caveats.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

/**
 * Trust Center: the public evaluation summary (task #1). Aggregates only (k of n and a 95% interval), never per-case
 * test data. If the summary cannot be read the page says "not published yet"; it never shows a guessed number.
 */
export function EvalSummary() {
  const { t } = useI18n();
  const [state, setState] = useState<LoadState>("loading");
  const [data, setData] = useState<PublicEvalSummary | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    getPublicEvalSummary(controller.signal)
      .then((summary) => {
        if (!active) return;
        setData(summary);
        setState("ready");
      })
      .catch(() => {
        if (!active) return;
        setState("unavailable");
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, []);

  return (
    <section className="card" aria-labelledby="trust-eval">
      <h2 id="trust-eval">{t("trust.eval.title")}</h2>
      <p className="muted">{t("trust.eval.hint")}</p>

      {state === "loading" && <p className="muted small" role="status">{t("common.loading")}</p>}
      {state === "unavailable" && <p className="muted" role="status">{t("trust.eval.unavailable")}</p>}

      {state === "ready" && data && (
        <>
          {data.mock && <p className="trust-mock" role="note">{t("trust.eval.mock")}</p>}

          {data.test ? (
            <Block title="trust.eval.test.title" block={data.test} />
          ) : (
            <p className="muted">{t("trust.eval.test.none")}</p>
          )}

          {data.dev && <Block title="trust.eval.dev.title" note="trust.eval.dev.note" block={data.dev} />}
        </>
      )}
    </section>
  );
}
