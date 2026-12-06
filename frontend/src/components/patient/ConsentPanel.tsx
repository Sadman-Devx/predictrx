import { useCallback, useEffect, useState, type FormEvent } from "react";
import "../../styles/consent.css";
import { useI18n, type MessageKey } from "../../i18n";
import { ApiRequestError } from "../../lib/api";
import { activeConsent, analysisConsent, CONSENT_SCOPES, consentsOf, listConsents, recordConsent, revokeConsent } from "../../lib/consent";
import { formatWhen } from "../../lib/format";
import type { ConsentRecord, ConsentScope, Patient } from "../../lib/types";
import { StatusPill, type Tone } from "../ui/StatusPill";

interface Props {
  patient: Patient;
  /** Called after a consent was recorded or withdrawn: the screen loads the patient again. */
  onChanged: () => Promise<void> | void;
}

const SCOPE_TEXT: Record<ConsentScope, { label: MessageKey; hint: MessageKey }> = {
  analysis: { label: "consent.scope.analysis", hint: "consent.scope.analysis.hint" },
  family_view: { label: "consent.scope.family_view", hint: "consent.scope.family_view.hint" },
  retain_images: { label: "consent.scope.retain_images", hint: "consent.scope.retain_images.hint" },
};

/** Stored as plain English role words (the field is "who gave consent": a role, never a full name). */
const GRANTED_BY: { value: string; key: MessageKey }[] = [
  { value: "Patient", key: "consent.by.patient" },
  { value: "Guardian", key: "consent.by.guardian" },
  { value: "Representative", key: "consent.by.caregiver" },
];

type Notice = { key: MessageKey } | null;

function grantError(err: unknown): Notice {
  if (err instanceof ApiRequestError) {
    const code = err.code?.toLowerCase();
    if (code === "conflict" || err.status === 409) return { key: "consent.error.save" };
  }
  return { key: "consent.error.save" };
}

/** One scope row. Each row manages its own "withdraw" confirmation so no second row can be changed by accident. */
function ScopeRow({
  scope,
  record,
  busy,
  onRecord,
  onRevoke,
}: {
  scope: ConsentScope;
  record: ConsentRecord | undefined;
  busy: boolean;
  onRecord: (scope: ConsentScope, grantedBy: string) => Promise<void>;
  onRevoke: (record: ConsentRecord) => Promise<void>;
}) {
  const { t, lang } = useI18n();
  const [grantedBy, setGrantedBy] = useState("Patient");
  const [confirming, setConfirming] = useState(false);

  const active = record ? !record.revoked_at : false;
  const statusKey: MessageKey = active ? "consent.status.active" : "consent.status.none";
  const tone: Tone = active ? "ok" : "stop";
  const whoKey = GRANTED_BY.find((g) => g.value === record?.granted_by)?.key;

  async function handleRecord(e: FormEvent) {
    e.preventDefault();
    setConfirming(false);
    await onRecord(scope, grantedBy);
  }

  return (
    <li className={`consent-row ${active ? "is-active" : "is-missing"}`}>
      <div className="consent-row__head">
        <div>
          <p className="consent-row__label">{t(SCOPE_TEXT[scope].label)}</p>
          <p className="consent-row__hint">{t(SCOPE_TEXT[scope].hint)}</p>
        </div>
        <StatusPill tone={tone}>{t(statusKey)}</StatusPill>
      </div>

      {active && record ? (
        <p className="consent-row__meta">
          {t("consent.givenBy", {
            who: whoKey ? t(whoKey) : (record.granted_by || "—"),
            when: formatWhen(record.granted_at, lang),
          })}
        </p>
      ) : null}
      {!active && record?.revoked_at ? (
        <p className="consent-row__meta">{formatWhen(record.revoked_at, lang)}</p>
      ) : null}

      {active && record ? (
        <div className="consent-row__actions">
          {!confirming ? (
            <button type="button" className="btn btn--sm btn--ghost-danger" disabled={busy} onClick={() => setConfirming(true)}>
              {t("consent.revoke")}
            </button>
          ) : (
            <div className="consent-confirm" role="alert">
              <span className="consent-confirm__text">{t("consent.revoke.ask")}</span>
              <div className="consent-confirm__actions">
                <button
                  type="button"
                  className="btn btn--sm btn--danger"
                  disabled={busy}
                  onClick={() => {
                    setConfirming(false);
                    void onRevoke(record);
                  }}
                >
                  {t("consent.revoke.yes")}
                </button>
                <button type="button" className="btn btn--sm btn--ghost" disabled={busy} onClick={() => setConfirming(false)}>
                  {t("consent.revoke.no")}
                </button>
              </div>
            </div>
          )}
        </div>
      ) : (
        <form className="consent-grant" onSubmit={handleRecord}>
          <label className="consent-grant__who">
            <span>{t("consent.form.by")}</span>
            <select className="field__input field__input--sm" value={grantedBy} onChange={(e) => setGrantedBy(e.target.value)} disabled={busy}>
              {GRANTED_BY.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {t(opt.key)}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" className="btn btn--sm btn--primary" disabled={busy}>
            {t("consent.record")}
          </button>
        </form>
      )}
      <span className="sr-only" aria-live="polite">{/* keeps status changes announced without moving focus */}</span>
    </li>
  );
}

/**
 * Per-patient consent, one row per scope (record / withdraw). The analysis-consent banner sits at the top: it reads
 * from the fetched consent records (truth), never from a guess.
 */
export function ConsentPanel({ patient, onChanged }: Props) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState<Notice>(null);
  const [records, setRecords] = useState<ConsentRecord[] | null>(consentsOf(patient));

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const list = await listConsents(patient.id);
      setRecords(consentsOf(list) ?? []);
    } catch {
      // Keep whatever we had; panel will show unknown rather than guessing.
      setRecords((prev) => prev ?? consentsOf(patient));
    } finally {
      setLoading(false);
    }
  }, [patient]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const analysis = analysisConsent(records);

  async function handleRecord(scope: ConsentScope, grantedBy: string) {
    setBusy(true);
    setNotice(null);
    try {
      await recordConsent(patient.id, scope, grantedBy);
      await refresh();
      await onChanged();
      setNotice({ key: "consent.saved" });
    } catch (err) {
      setNotice(grantError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleRevoke(record: ConsentRecord) {
    setBusy(true);
    setNotice(null);
    try {
      await revokeConsent(patient.id, record.id);
      await refresh();
      await onChanged();
      setNotice({ key: "consent.revoked" });
    } catch {
      setNotice({ key: "consent.error.revoke" });
    } finally {
      setBusy(false);
    }
  }

  const bannerTone: Tone = analysis === true ? "ok" : analysis === false ? "stop" : "warn";

  return (
    <section className="card consent-panel" aria-labelledby="consent-heading">
      <div className="consent-panel__head">
        <div>
          <p className="eyebrow">{t("consent.title")}</p>
          <h2 id="consent-heading" className="consent-panel__title">{t("consent.title")}</h2>
          <p className="consent-panel__lede">{t("consent.hint")}</p>
        </div>
      </div>

      <div className={`consent-banner tone-${bannerTone}`} role="status" aria-live="polite">
        <span className="consent-banner__dot" aria-hidden="true" />
        <p className="consent-banner__text">
          {analysis === true
            ? t("consent.banner.active")
            : analysis === false
              ? `${t("consent.banner.missing.title")} ${t("consent.banner.missing.text")}`
              : `${t("consent.banner.unknown.title")} ${t("consent.banner.unknown.text")}`}
        </p>
      </div>

      {notice ? <p className={`form-feedback ${notice.key.includes("error") ? "is-error" : "is-ok"}`}>{t(notice.key)}</p> : null}
      {loading ? <p className="muted small">{t("common.loading")}</p> : null}

      <ul className="consent-list">
        {CONSENT_SCOPES.map((scope) => (
          <ScopeRow
            key={scope}
            scope={scope}
            record={activeConsent(records, scope) ?? records?.find((r) => r.scope === scope)}
            busy={busy || loading}
            onRecord={handleRecord}
            onRevoke={handleRevoke}
          />
        ))}
      </ul>
    </section>
  );
}
