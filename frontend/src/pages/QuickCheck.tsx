import { useCallback, useEffect, useRef, useState } from "react";
import "../styles/quickcheck.css";
import "../styles/v3.css";
import { DuplicateCard } from "../components/analysis/DuplicateCard";
import { EvidencePanel } from "../components/analysis/EvidencePanel";
import { CounterSlip } from "../components/counter/CounterSlip";
import { DrugAutocomplete } from "../components/medication/DrugAutocomplete";
import { ResolutionDetail } from "../components/medication/ResolutionDetail";
import { ResolveBadge } from "../components/medication/ResolveBadge";
import { PageHeader } from "../components/ui/PageHeader";
import { SeverityBadge } from "../components/ui/SeverityBadge";
import { useI18n, type MessageKey } from "../i18n";
import { ApiRequestError } from "../lib/api";
import { resolveMedications, type DrugSuggestion, type ResolveResult, type ResolvedMedication } from "../lib/drugs";
import { counterCheck, type CounterItem, type CounterResult } from "../lib/quickCheck";

/** The server accepts at most this many medicines per counter check (COUNTER_CHECK_MAX_ITEMS, default 10). */
const MAX_ROWS = 10;
/** Idle timeout: the screen clears itself so the next customer never sees the last one's medicines. */
const IDLE_MS = 120_000;
const WARN_MS = 15_000;
const ACTIVITY_EVENTS = ["keydown", "pointerdown", "pointermove", "touchstart", "wheel"] as const;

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
  | { kind: "done"; result: CounterResult; medicines: number };

/** A row takes part in the check only when the resolver found a generic AND, for a spelling match, the person confirmed it. */
function resolvedOf(row: Row): ResolvedMedication | null {
  if (typeof row.result !== "object" || row.result.status !== "resolved") return null;
  if (row.result.match_type === "fuzzy" && !row.confirmed) return null;
  return row.result;
}

function drugIdOf(row: Row): number | null {
  const res = resolvedOf(row);
  return res && typeof res.drug_id === "number" ? res.drug_id : null;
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
 * Route: /quick-check (staff). The pharmacy counter: a pharmacist types medicine names and sees the KNOWN interactions
 * and any repeated medicine, in ONE server call.
 *
 * Built for the counter: large type, Enter adds, Ctrl+Enter checks, "New customer" wipes everything, the screen clears
 * itself when idle, and a badge says no names are saved. "No record" is never worded as "safe", spelling matches must be
 * confirmed, anything not checked is listed, and the slip has generic names only (no dose).
 */
export default function QuickCheck() {
  const { t } = useI18n();
  const [rows, setRows] = useState<Row[]>([]);
  const [check, setCheck] = useState<Check>({ kind: "idle" });
  const [boxKey, setBoxKey] = useState(0); // remounting the search box puts the cursor back in it
  const [notice, setNotice] = useState<MessageKey | null>(null);
  const [idleLeft, setIdleLeft] = useState<number | null>(null);
  const nextId = useRef(1);
  const seq = useRef(new Map<number, number>()); // latest request number per row: a stale answer never overwrites a newer one
  const runSeq = useRef(0);
  const lastActivity = useRef(Date.now());
  const printing = useRef(false);

  const clearResult = useCallback(() => {
    runSeq.current += 1; // an answer still on its way belongs to an older list
    setCheck({ kind: "idle" });
  }, []);

  /** Wipes the whole screen: rows, result, errors, pending requests. */
  const wipe = useCallback((message: MessageKey) => {
    seq.current.clear();
    runSeq.current += 1;
    nextId.current = 1;
    setRows([]);
    setCheck({ kind: "idle" });
    setIdleLeft(null);
    setNotice(message);
    setBoxKey((k) => k + 1);
    lastActivity.current = Date.now();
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
      setNotice(null);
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

  const pending = rows.some((r) => r.result === "loading");
  const withDrug = rows.filter((r) => drugIdOf(r) !== null).length;
  const running = check.kind === "running";
  const canRun = !pending && !running && withDrug >= 2;
  const full = rows.length >= MAX_ROWS;
  const hasContent = rows.length > 0 || check.kind !== "idle";

  const onRun = useCallback(async () => {
    if (!canRun) return;
    const run = ++runSeq.current;
    // Every row is sent. A row without a usable drug goes with drug_id null, so the server lists it as "not checked".
    const items: CounterItem[] = rows.map((r) => ({ drug_id: drugIdOf(r), typed: r.typed, strength: r.strength }));
    const medicines = new Set(items.map((i) => i.drug_id).filter((x): x is number => x !== null)).size;

    setNotice(null);
    setCheck({ kind: "running" });
    try {
      const result = await counterCheck(items);
      if (run !== runSeq.current) return;
      setCheck({ kind: "done", result, medicines });
    } catch (err) {
      if (run !== runSeq.current) return;
      setCheck({ kind: "error", key: errorKeyFor(err) });
    }
  }, [canRun, rows]);

  // Ctrl/Cmd + Enter runs the check from anywhere on the page (Enter alone only adds a medicine).
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        void onRun();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onRun]);

  // Idle timeout: warn for the last WARN_MS, then clear. Any activity restarts the clock.
  useEffect(() => {
    const bump = () => {
      lastActivity.current = Date.now();
    };
    for (const ev of ACTIVITY_EVENTS) window.addEventListener(ev, bump, { passive: true });
    const timer = window.setInterval(() => {
      if (!hasContent || printing.current) {
        setIdleLeft(null);
        return;
      }
      const left = IDLE_MS - (Date.now() - lastActivity.current);
      if (left <= 0) wipe("qc.idle.cleared");
      else setIdleLeft(left <= WARN_MS ? Math.ceil(left / 1000) : null);
    }, 1000);
    return () => {
      for (const ev of ACTIVITY_EVENTS) window.removeEventListener(ev, bump);
      window.clearInterval(timer);
    };
  }, [hasContent, wipe]);

  function onPrint() {
    printing.current = true;
    document.body.classList.add("qc-printing");
    const done = () => {
      document.body.classList.remove("qc-printing");
      window.removeEventListener("afterprint", done);
      printing.current = false;
      lastActivity.current = Date.now();
    };
    window.addEventListener("afterprint", done);
    window.print();
  }

  return (
    <section className="qc-page qc-counter">
      <PageHeader title={t("qc.title")} subtitle={t("qc.subtitle")} />

      <div className="qc-topbar">
        <span className="qc-nodata" title={t("qc.badge.noDataHint")}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
            <rect x="4" y="11" width="16" height="10" rx="2" />
            <path d="M8 11V7a4 4 0 0 1 8 0v4" />
          </svg>
          {t("qc.badge.noData")}
        </span>
        <span className="muted small">{t("qc.badge.noDataHint")}</span>
        <button type="button" className="btn secondary" disabled={!hasContent || running} onClick={() => wipe("qc.new.done")}>
          {t("qc.new")}
        </button>
      </div>

      <div className="card qc-note" role="note">
        <p>{t("qc.note")}</p>
      </div>

      {idleLeft !== null && (
        <div className="qc-idle" role="alert">
          <p>{t("qc.idle.warn", { n: idleLeft })}</p>
          <button type="button" className="btn" onClick={() => { lastActivity.current = Date.now(); setIdleLeft(null); }}>
            {t("qc.idle.keep")}
          </button>
        </div>
      )}

      <div role="status" aria-live="polite">
        {notice && <p className="qc-cleared muted">{t(notice)}</p>}
      </div>

      <div className="card">
        <DrugAutocomplete key={boxKey} autoFocus onPick={onPick} onSubmitText={(txt) => add(txt)} disabled={full} />
        <p className="muted small">{t("qc.enterHint")} {t("qc.runHint")}</p>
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
            <button type="button" className="btn secondary" disabled={running} onClick={() => wipe("qc.new.done")}>{t("qc.reset")}</button>
          )}
          {!canRun && !running && <p id="qc-hint" className="muted small">{t("qc.need")}</p>}
        </div>
      </div>

      <div role="status" aria-live="polite">
        {check.kind === "error" && <p className="alert" role="alert">{t(check.key)}</p>}
      </div>

      {check.kind === "done" && (
        <>
          <section className="card qc-result" aria-labelledby="qc-result-title">
            <h2 id="qc-result-title">{t("qc.result.title")}</h2>

            <p className="muted small">
              {t("qc.result.summary", { pairs: check.result.n_pairs_checked, n: check.medicines })}
            </p>

            {/* F2.2: the same generic entered more than once, shown first. */}
            {check.result.duplicates.length > 0 && <DuplicateCard groups={check.result.duplicates} />}

            {check.result.pairs.length === 0 ? (
              <div className="pcard-notes" role="note">
                <p>{t("qc.result.none")}</p>
              </div>
            ) : (
              <>
                <h3>{t("qc.result.found")}</h3>
                <ul className="qc-pairs">
                  {check.result.pairs.map((p) => {
                    const entered = [...p.entered_names_a, ...p.entered_names_b];
                    return (
                      <li key={`${p.drug_a.id}-${p.drug_b.id}`} className="qc-pair">
                        <div className="qc-pair-head">
                          <strong>{p.drug_a.generic_name} + {p.drug_b.generic_name}</strong>
                          <SeverityBadge severity={p.severity} />
                        </div>
                        {entered.length > 0 && <p className="small qc-entered">{t("qc.result.entered", { names: entered.join(", ") })}</p>}
                        {p.severity_conflict && <p className="small" role="note">{t("qc.result.conflict")}</p>}
                        {p.evidence.length === 0 && <p className="small muted">{t("qc.result.noSource")}</p>}
                        {/* F2.2: the same evidence panel as the analysis result: source, excerpt, link. No confidence bar here. */}
                        <EvidencePanel
                          evidence={p.evidence}
                          confidence={0}
                          hideConfidence
                          basis={{
                            verification_status: p.severity_conflict ? "conflict" : "unverified",
                            evidence_count: p.evidence.length,
                            sources: [...new Set(p.evidence.map((e) => e.source_name || e.source).filter(Boolean))],
                          }}
                        />
                      </li>
                    );
                  })}
                </ul>
              </>
            )}

            {check.result.no_record.length > 0 && (
              <div className="pcard-notes" role="note">
                <h3>{t("qc.result.noRecord.title")}</h3>
                <ul>
                  {check.result.no_record.map((p) => (
                    <li key={`${p.drug_a.id}-${p.drug_b.id}`}>{p.drug_a.generic_name} + {p.drug_b.generic_name}</li>
                  ))}
                </ul>
                {/* "No record" is never "safe". */}
                <p>{t("qc.result.noRecord.note")}</p>
              </div>
            )}

            {check.result.not_checked.length > 0 && (
              <div className="qc-excluded">
                <h3>{t("qc.result.excluded.title")}</h3>
                <ul>
                  {check.result.not_checked.map((n) => (
                    <li key={n.index} className="small">{t(`qc.result.notChecked.${n.reason}`, { name: n.typed || "—" })}</li>
                  ))}
                </ul>
              </div>
            )}

            <div className="entry-footer">
              <button type="button" className="btn secondary" onClick={onPrint}>{t("qc.print")}</button>
              <p className="muted small">{t("qc.print.hint")}</p>
            </div>
          </section>

          <CounterSlip result={check.result} />
        </>
      )}
    </section>
  );
}
