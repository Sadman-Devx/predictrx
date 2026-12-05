import { useCallback, useRef, useState } from "react";
import "../styles/quickcheck.css";
import { DrugAutocomplete } from "../components/medication/DrugAutocomplete";
import { ResolutionDetail } from "../components/medication/ResolutionDetail";
import { ResolveBadge } from "../components/medication/ResolveBadge";
import { PageHeader } from "../components/ui/PageHeader";
import { SeverityBadge } from "../components/ui/SeverityBadge";
import { useI18n, type MessageKey } from "../i18n";
import { ApiRequestError } from "../lib/api";
import { findDrugId } from "../lib/clinical";
import { resolveMedications, type DrugSuggestion, type ResolveResult, type ResolvedMedication } from "../lib/drugs";
import { checkInteractions, type QuickCheckResult } from "../lib/quickCheck";

/** A client limit so one click cannot ask for a huge number of pairs. The server's resolver accepts up to 30 per call. */
const MAX_ROWS = 10;

type Row = {
  id: number;
  typed: string;
  strength?: string;
  result: ResolveResult | "loading" | "error";
  /** A spelling (fuzzy) match is never used until the person says "yes, this is the medicine". */
  confirmed: boolean;
};

type Check =
  | { kind: "idle" }
  | { kind: "running" }
  | { kind: "error"; key: MessageKey }
  | { kind: "done"; result: QuickCheckResult | null; medicines: number; noId: string[]; left: string[] };

/** A row takes part in the check only when the resolver found a generic AND, for a spelling match, the person confirmed it. */
function resolvedOf(row: Row): ResolvedMedication | null {
  if (typeof row.result !== "object" || row.result.status !== "resolved") return null;
  if (row.result.match_type === "fuzzy" && !row.confirmed) return null;
  return row.result;
}

function genericKey(generic: string): string {
  return generic.trim().toLowerCase();
}

function errorKeyFor(err: unknown): MessageKey {
  if (err instanceof ApiRequestError) {
    if (err.status === 0) return "login.network";
    if (err.status === 429) return "qc.error.tooMany";
    if (err.status >= 500) return "login.server";
  }
  return "qc.error";
}

/**
 * Route: /quick-check (staff). A pharmacist types a few medicine names and sees the KNOWN interactions between them.
 *
 * No patient is involved and nothing is saved. It reuses the resolver, the drug lookup and the existing interaction
 * lookup. "No record found" is never worded as "safe", spelling matches must be confirmed, and anything that could
 * not be checked is listed instead of being dropped silently.
 */
export default function QuickCheck() {
  const { t } = useI18n();
  const [rows, setRows] = useState<Row[]>([]);
  const [check, setCheck] = useState<Check>({ kind: "idle" });
  const nextId = useRef(1);
  const seq = useRef(new Map<number, number>()); // latest request number per row: a stale answer never overwrites a newer one
  const runSeq = useRef(0);

  const clearResult = useCallback(() => {
    runSeq.current += 1; // an answer still on its way belongs to an older list
    setCheck({ kind: "idle" });
  }, []);

  const resolve = useCallback(
    async (id: number, name: string, strength?: string) => {
      const n = (seq.current.get(id) ?? 0) + 1;
      seq.current.set(id, n);
      clearResult();
      setRows((rs) => rs.map((r) => (r.id === id ? { ...r, typed: name, strength, result: "loading", confirmed: false } : r)));
      try {
        const { results } = await resolveMedications([{ name, strength }]);
        if (seq.current.get(id) !== n) return;
        setRows((rs) => rs.map((r) => (r.id === id ? { ...r, result: results[0] ?? "error" } : r)));
      } catch {
        if (seq.current.get(id) !== n) return;
        setRows((rs) => rs.map((r) => (r.id === id ? { ...r, result: "error" } : r)));
      }
    },
    [clearResult],
  );

  const add = useCallback(
    (name: string, strength?: string) => {
      if (rows.length >= MAX_ROWS) return;
      const id = nextId.current++;
      setRows((rs) => [...rs, { id, typed: name, strength, result: "loading", confirmed: false }]);
      void resolve(id, name, strength);
    },
    [resolve, rows.length],
  );

  const onPick = (s: DrugSuggestion) => add(s.name, s.strength || undefined);

  function remove(id: number) {
    seq.current.delete(id);
    clearResult();
    setRows((rs) => rs.filter((r) => r.id !== id));
  }

  function confirmFuzzy(id: number) {
    clearResult();
    setRows((rs) => rs.map((r) => (r.id === id ? { ...r, confirmed: true } : r)));
  }

  function startOver() {
    seq.current.clear();
    clearResult();
    setRows([]);
  }

  const pending = rows.some((r) => r.result === "loading");
  const usable = new Set(rows.map(resolvedOf).filter((r): r is ResolvedMedication => r !== null).map((r) => genericKey(r.generic)));
  const running = check.kind === "running";
  const canRun = !pending && !running && usable.size >= 2;
  const full = rows.length >= MAX_ROWS;

  async function onRun() {
    if (!canRun) return;
    const run = ++runSeq.current;

    // one entry per generic name, in the order typed
    const generics = new Map<string, string>();
    for (const r of rows) {
      const res = resolvedOf(r);
      if (res && !generics.has(genericKey(res.generic))) generics.set(genericKey(res.generic), res.generic.trim());
    }
    const left = rows.filter((r) => resolvedOf(r) === null).map((r) => r.typed);

    setCheck({ kind: "running" });
    try {
      const entries = await Promise.all([...generics.values()].map(async (name) => ({ name, id: await findDrugId(name) })));
      if (run !== runSeq.current) return;

      const known = entries.filter((e): e is { name: string; id: number } => e.id !== null);
      const noId = entries.filter((e) => e.id === null).map((e) => e.name);

      // Fewer than two checkable medicines: say so. An empty result here would read like "no interaction".
      if (known.length < 2) {
        setCheck({ kind: "done", result: null, medicines: known.length, noId, left });
        return;
      }

      const result = await checkInteractions(known.map((e) => e.id));
      if (run !== runSeq.current) return;
      setCheck({ kind: "done", result, medicines: known.length, noId, left });
    } catch (err) {
      if (run !== runSeq.current) return;
      setCheck({ kind: "error", key: errorKeyFor(err) });
    }
  }

  return (
    <section className="qc-page">
      <PageHeader title={t("qc.title")} subtitle={t("qc.subtitle")} />

      <div className="card qc-note" role="note">
        <p>{t("qc.note")}</p>
      </div>

      <div className="card">
        <DrugAutocomplete onPick={onPick} onSubmitText={(txt) => add(txt)} disabled={full} />
        {full && <p className="muted small">{t("qc.max", { n: MAX_ROWS })}</p>}

        <h2 className="med-list-title">{t("med.list.title")}</h2>
        {rows.length === 0 && <p className="muted">{t("med.list.empty")}</p>}

        <ul className="med-list" aria-live="polite">
          {rows.map((r) => {
            const res = typeof r.result === "object" ? r.result : null;
            const fuzzyPending = res !== null && res.status === "resolved" && res.match_type === "fuzzy" && !r.confirmed;
            const left = typeof r.result === "object" && resolvedOf(r) === null;
            return (
              <li key={r.id} className="med-row">
                <div className="med-main">
                  <strong>{r.typed}{r.strength ? ` ${r.strength}` : ""}</strong>

                  {r.result === "loading" && <span className="muted small">{t("med.resolving")}</span>}

                  {r.result === "error" && (
                    <span className="med-error">
                      {t("med.error")}{" "}
                      <button type="button" className="link-btn" onClick={() => void resolve(r.id, r.typed, r.strength)}>
                        {t("med.retry")}
                      </button>
                    </span>
                  )}

                  {res && (
                    <>
                      <ResolveBadge result={res} />
                      <ResolutionDetail result={res} onPickCandidate={(c) => void resolve(r.id, c)} />
                    </>
                  )}

                  {fuzzyPending && res && res.status === "resolved" && (
                    <div className="qc-fuzzy" role="group" aria-label={t("qc.fuzzy.ask", { generic: res.generic })}>
                      <p>{t("qc.fuzzy.ask", { generic: res.generic })}</p>
                      <button type="button" className="btn secondary" onClick={() => confirmFuzzy(r.id)}>
                        {t("qc.fuzzy.yes", { generic: res.generic })}
                      </button>
                    </div>
                  )}

                  {left && <span className="muted small">{t("qc.row.excluded")}</span>}
                </div>
                <button type="button" className="btn secondary" onClick={() => remove(r.id)} aria-label={`${t("med.remove")}: ${r.typed}`}>
                  {t("med.remove")}
                </button>
              </li>
            );
          })}
        </ul>

        <div className="entry-footer">
          <button type="button" className="btn" disabled={!canRun} onClick={() => void onRun()} aria-describedby="qc-hint">
            {t(running ? "qc.running" : "qc.run")}
          </button>
          {rows.length > 0 && (
            <button type="button" className="btn secondary" disabled={running} onClick={startOver}>{t("qc.reset")}</button>
          )}
          {!canRun && !running && <p id="qc-hint" className="muted small">{t("qc.need")}</p>}
        </div>
      </div>

      <div role="status" aria-live="polite">
        {check.kind === "error" && <p className="alert" role="alert">{t(check.key)}</p>}
      </div>

      {check.kind === "done" && (
        <section className="card qc-result" aria-labelledby="qc-result-title">
          <h2 id="qc-result-title">{t("qc.result.title")}</h2>

          {check.result === null ? (
            <p>{t("qc.need")}</p>
          ) : (
            <>
              <p className="muted small">
                {check.result.checked_pairs === null
                  ? t("qc.result.summaryN", { n: check.medicines })
                  : t("qc.result.summary", { pairs: check.result.checked_pairs, n: check.medicines })}
              </p>

              {check.result.pairs.length === 0 ? (
                <div className="pcard-notes" role="note">
                  <p>{t("qc.result.none")}</p>
                </div>
              ) : (
                <>
                  <h3>{t("qc.result.found")}</h3>
                  <ul className="qc-pairs">
                    {check.result.pairs.map((p) => (
                      <li key={p.id} className="qc-pair">
                        <div className="qc-pair-head">
                          <strong>{p.drug_a} + {p.drug_b}</strong>
                          <SeverityBadge severity={p.severity} />
                        </div>
                        {p.mechanism && (
                          <p className="small"><span className="muted">{t("qc.result.mechanism")}:</span> {p.mechanism}</p>
                        )}
                        <p className="small muted">
                          {p.no_source ? (
                            t("qc.result.noSource")
                          ) : (
                            <>
                              {t("qc.result.source")}: {p.source}
                              {p.source_ref && (
                                <>
                                  {" · "}
                                  {/^https?:\/\//i.test(p.source_ref) ? (
                                    <a href={p.source_ref} target="_blank" rel="noreferrer">{p.source_ref}</a>
                                  ) : (
                                    p.source_ref
                                  )}
                                </>
                              )}
                            </>
                          )}
                        </p>
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </>
          )}

          {(check.noId.length > 0 || check.left.length > 0) && (
            <div className="qc-excluded">
              <h3>{t("qc.result.excluded.title")}</h3>
              {check.noId.length > 0 && <p className="small">{t("qc.result.excluded.noId", { names: check.noId.join(", ") })}</p>}
              {check.left.length > 0 && <p className="small">{t("qc.result.excluded.unconfirmed", { names: check.left.join(", ") })}</p>}
            </div>
          )}
        </section>
      )}
    </section>
  );
}
