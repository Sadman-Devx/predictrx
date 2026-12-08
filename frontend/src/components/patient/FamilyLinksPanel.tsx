import { useCallback, useEffect, useState, type FormEvent } from "react";
import "../../styles/family-links.css";
import "../../styles/v3.css";
import { useI18n, type MessageKey } from "../../i18n";
import { activeConsent, consentsOf } from "../../lib/consent";
import { formatWhen } from "../../lib/format";
import {
  familyLinkErrorKey,
  inviteFamilyMember,
  listFamilyLinks,
  setFamilyNotify,
  unlinkFamilyMember,
  type FamilyLinkRow,
} from "../../lib/familyLinks";
import type { Patient } from "../../lib/types";
import { StatusPill } from "../ui/StatusPill";

interface Props {
  patient: Patient;
}

type LoadState = "loading" | "ready" | "error";
type Notice = { key: MessageKey; vars?: Record<string, string> } | null;

/**
 * Family access panel (task #10), shown on the patient screen under the Consent panel.
 *
 * A family member can only be linked while the patient has an ACTIVE family-view consent; the server enforces that
 * (403 `family_consent_required`) and this panel says so before the doctor types anything. Nothing is guessed:
 * if the patient data does not say whether the consent is active, the form stays usable and the server decides.
 * The invitation email carries no patient information (backend/apps/patients/invites.py).
 */
export function FamilyLinksPanel({ patient }: Props) {
  const { t, lang } = useI18n();

  // ---- is a family-view consent active? ("unknown" = the server did not send the consent list) ----
  const consents = consentsOf(patient);
  const familyConsent = consents ? activeConsent(consents, "family_view") : null;
  const consentState: "active" | "missing" | "unknown" = consents === null ? "unknown" : familyConsent ? "active" : "missing";
  // Reload the links whenever the consent situation changes: withdrawing the consent switches every link off on the server.
  const consentStamp = consents === null ? "unknown" : familyConsent ? `c${familyConsent.id}` : "none";

  // ---- links ----
  const [links, setLinks] = useState<FamilyLinkRow[]>([]);
  const [state, setState] = useState<LoadState>("loading");

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const rows = await listFamilyLinks(patient.id, signal);
        if (signal?.aborted) return;
        setLinks(rows);
        setState("ready");
      } catch {
        if (signal?.aborted) return;
        setState("error");
      }
    },
    [patient.id],
  );

  useEffect(() => {
    const controller = new AbortController();
    setState("loading");
    void load(controller.signal);
    return () => controller.abort();
  }, [load, consentStamp]);

  // ---- form ----
  const [email, setEmail] = useState("");
  const [relationship, setRelationship] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<MessageKey | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [confirmId, setConfirmId] = useState<number | null>(null);
  // F3.4: the consent confirmation must be ticked before the alert email can be switched ON. Switching OFF needs nothing.
  const [consentTicked, setConsentTicked] = useState<Set<number>>(new Set());
  const [notifyError, setNotifyError] = useState<number | null>(null);

  async function onToggleNotify(row: FamilyLinkRow, enabled: boolean) {
    if (busy) return;
    setBusy(true);
    setNotifyError(null);
    try {
      const updated = await setFamilyNotify(patient.id, row.id, enabled);
      if (updated) setLinks((rows) => rows.map((r) => (r.id === updated.id ? updated : r)));
      else await load();
    } catch {
      setNotifyError(row.id);
    } finally {
      setBusy(false);
    }
  }

  const formLocked = consentState === "missing";
  const canSend = !busy && !formLocked && email.trim() !== "" && relationship.trim() !== "";

  async function onInvite(e: FormEvent) {
    e.preventDefault();
    if (!canSend) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    const sentTo = email.trim();
    try {
      const res = await inviteFamilyMember(patient.id, { email: sentTo, relationship, display_name: name });
      setNotice({ key: res.invited ? "family.links.sent" : "family.links.linked", vars: { email: sentTo } });
      setEmail("");
      setRelationship("");
      setName("");
      await load();
    } catch (err) {
      setError(familyLinkErrorKey(err));
    } finally {
      setBusy(false);
    }
  }

  async function onUnlink(linkId: number) {
    if (busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await unlinkFamilyMember(patient.id, linkId);
      setConfirmId(null);
      setNotice({ key: "family.links.unlinked" });
      await load();
    } catch (err) {
      setError(familyLinkErrorKey(err, "family.links.err.unlink"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card family-links" aria-labelledby="fl-title">
      <h2 id="fl-title">{t("family.links.title")}</h2>
      <p className="muted">{t("family.links.hint")}</p>

      {consentState === "missing" && (
        <div className="fl-banner fl-banner-warn" role="note">
          <StatusPill tone="warn">{t("family.links.consentNeeded.title")}</StatusPill>
          <p>{t("family.links.consentNeeded.text")}</p>
        </div>
      )}
      {consentState === "unknown" && <p className="muted small">{t("family.links.consentUnknown")}</p>}

      <div role="status" aria-live="polite">
        {notice && <p className="fl-notice">{t(notice.key, notice.vars)}</p>}
      </div>
      {error && <p className="alert" role="alert">{t(error)}</p>}

      <h3>{t("family.links.list.title")}</h3>
      {state === "loading" && <p className="muted small" role="status">{t("common.loading")}</p>}
      {state === "error" && (
        <p className="alert" role="alert">
          {t("family.links.error.load")}{" "}
          <button type="button" className="link-btn" onClick={() => { setState("loading"); void load(); }}>{t("common.retry")}</button>
        </p>
      )}
      {state === "ready" && links.length === 0 && <p className="muted">{t("family.links.empty")}</p>}

      {state === "ready" && links.length > 0 && (
        <ul className="fl-list">
          {links.map((row) => {
            const asking = confirmId === row.id;
            const title = row.family_display_name || row.family_email || `#${row.id}`;
            return (
              <li key={row.id} className="fl-row">
                <div className="fl-main">
                  <strong>{title}</strong>
                  {row.family_display_name && row.family_email && <span className="muted small">{row.family_email}</span>}
                  {row.relationship && <span className="muted small">{t("family.relationship", { r: row.relationship })}</span>}
                  {!row.access_active && <span className="muted small">{t("family.links.access.offHint")}</span>}
                </div>

                <div className="fl-side">
                  <StatusPill tone={row.access_active ? "ok" : "neutral"}>
                    {t(row.access_active ? "family.links.access.on" : "family.links.access.off")}
                  </StatusPill>
                  {row.is_active && !asking && (
                    <button type="button" className="btn secondary" disabled={busy} onClick={() => { setConfirmId(row.id); setError(null); setNotice(null); }}>
                      {t("family.links.unlink")}
                    </button>
                  )}
                </div>

                {row.is_active && (
                  <div className="fam-notify">
                    <p><strong>{t("family.links.notify.label")}</strong> · {t(row.notify_enabled ? "family.links.notify.on" : "family.links.notify.off")}</p>
                    <p className="muted small">{t("family.links.notify.hint")}</p>

                    {!row.notify_enabled && (
                      /* L3.3 consent wording: DRAFT, needs clinician review before release (see i18n/v2 keys family.links.notify.consent). */
                      <label>
                        <input
                          type="checkbox"
                          checked={consentTicked.has(row.id)}
                          disabled={busy}
                          onChange={(e) =>
                            setConsentTicked((s) => {
                              const next = new Set(s);
                              if (e.target.checked) next.add(row.id);
                              else next.delete(row.id);
                              return next;
                            })
                          }
                        />
                        <span>{t("family.links.notify.consent")}</span>
                      </label>
                    )}
                    {!row.notify_enabled && !consentTicked.has(row.id) && (
                      <p className="muted small">{t("family.links.notify.consentNeeded")}</p>
                    )}

                    <div>
                      <button
                        type="button"
                        className="btn secondary"
                        disabled={busy || (!row.notify_enabled && !consentTicked.has(row.id))}
                        aria-pressed={row.notify_enabled}
                        onClick={() => void onToggleNotify(row, !row.notify_enabled)}
                      >
                        {t(row.notify_enabled ? "family.links.notify.turnOff" : "family.links.notify.turnOn", { name: title })}
                      </button>
                    </div>

                    {notifyError === row.id && <p className="alert" role="alert">{t("family.links.notify.error")}</p>}

                    <p className="muted small">
                      {row.last_alert_at
                        ? t("family.links.lastAlert", { when: formatWhen(row.last_alert_at, lang) })
                        : t("family.links.lastAlert.never")}
                      {" · "}
                      {t("family.links.lastAlert.note")}
                    </p>
                  </div>
                )}

                {asking && (
                  <div className="fl-confirm" role="group" aria-label={t("family.links.unlink.ask")}>
                    <p>{t("family.links.unlink.ask")}</p>
                    <div className="row">
                      <button type="button" className="btn" disabled={busy} onClick={() => void onUnlink(row.id)}>
                        {busy ? t("consent.saving") : t("family.links.unlink.yes")}
                      </button>
                      <button type="button" className="btn secondary" disabled={busy} onClick={() => setConfirmId(null)}>
                        {t("family.links.unlink.no")}
                      </button>
                    </div>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}

      <form className="fl-form" onSubmit={onInvite} aria-label={t("family.links.form.title")}>
        <h3>{t("family.links.form.title")}</h3>

        <div className="fl-fields">
          <label className="field">
            {t("family.links.form.email")}
            <input
              type="email" value={email} onChange={(e) => setEmail(e.target.value)}
              autoComplete="off" inputMode="email" maxLength={254} required disabled={busy || formLocked}
            />
          </label>
          <label className="field">
            {t("family.links.form.relationship")}
            <input
              type="text" value={relationship} onChange={(e) => setRelationship(e.target.value)}
              autoComplete="off" maxLength={30} required disabled={busy || formLocked}
            />
          </label>
          <label className="field">
            {t("family.links.form.name")}
            <input
              type="text" value={name} onChange={(e) => setName(e.target.value)}
              autoComplete="off" maxLength={150} disabled={busy || formLocked}
            />
          </label>
        </div>

        <p className="muted small">{t("family.links.form.note")}</p>

        <div className="row">
          <button type="submit" className="btn" disabled={!canSend}>
            {busy ? t("family.links.form.sending") : t("family.links.form.send")}
          </button>
        </div>
      </form>
    </section>
  );
}
