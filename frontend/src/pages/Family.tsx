import { useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import "../styles/family.css";
import "../styles/family-links.css";
import "../styles/v3.css";
import { PulseStrip } from "../components/family/PulseStrip";
import { PageHeader } from "../components/ui/PageHeader";
import { SeverityBadge } from "../components/ui/SeverityBadge";
import { useFamilyList } from "../hooks/useFamily";
import { useI18n } from "../i18n";
import { hasNewUpdate, isMuted, setMuted } from "../lib/familyPrefs";

/**
 * Family view, step 1 (Day 9, NRB): the patients that a doctor has shared with the signed-in family member.
 * Read-only. A patient appears here only while the server reports an active family link AND an active consent.
 *
 * #9:  each card also shows the highest concern level of the latest completed analysis (badge = colour + shape + text).
 * #12: a family account that is not linked to anyone yet sees a clear "waiting for a clinician" state, with what happens next.
 */
export default function Family() {
  const { t } = useI18n();
  const { user } = useAuth();
  const { patients, state, retry } = useFamilyList();
  // Mute is a per-device choice: it only hides the highlight and the new-update mark here.
  const [mutedTick, setMutedTick] = useState(0);
  void mutedTick;

  return (
    <section>
      <PageHeader title={t("family.title")} subtitle={t("family.subtitle")} />
      <PulseStrip />

      {state === "loading" && (
        <div className="card" aria-busy="true">
          <p className="muted" role="status">{t("common.loading")}</p>
        </div>
      )}

      {state === "error" && (
        <div className="card empty">
          <p className="alert" role="alert">{t("family.list.error")}</p>
          <button type="button" className="btn" onClick={retry}>{t("common.retry")}</button>
        </div>
      )}

      {state === "ready" && patients.length === 0 && (
        <div className="card empty family-waiting" role="status">
          <h2>{t("family.waiting.title")}</h2>
          <p>{t("family.waiting.text")}</p>
          <ol className="family-steps">
            <li>{t("family.waiting.step1")}</li>
            <li>{t("family.waiting.step2")}</li>
            <li>{t("family.waiting.step3")}</li>
          </ol>
          <button type="button" className="btn secondary" onClick={retry}>{t("family.waiting.refresh")}</button>
        </div>
      )}

      {state === "ready" && patients.length > 0 && (
        <>
          <h2>{t("family.list.title")}</h2>
          <ul className="patient-grid">
            {patients.map((p) => {
              const muted = isMuted(user?.id, p.id);
              const attention = p.needs_review && !muted;
              const isNew = !muted && hasNewUpdate(user?.id, p.id, p.updated_at);
              return (
                <li key={p.id}>
                  <Link to={`/family/${p.id}`} className={`patient-card${attention ? " fam-needs" : ""}`}>
                    <span className="fam-item-head">
                      <span className="patient-code">{p.patient_code || `#${p.id}`}</span>
                      {isNew && <span className="fam-new">{t("family.newAlert")}</span>}
                    </span>
                    {p.relationship && <span className="patient-meta">{t("family.relationship", { r: p.relationship })}</span>}
                    <span className="patient-meta">{t("family.severity.label")}</span>
                    {p.severity ? (
                      <SeverityBadge severity={p.severity} />
                    ) : (
                      <span className="patient-meta">{t("family.sev.none")}</span>
                    )}
                    {/* "Needs attention": text + triangle shape + highlighted card, never colour alone. */}
                    {attention && (
                      <span className="fam-chip fam-needs-chip">
                        <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true"><path d="M6 1 11.5 11h-11z" /></svg>
                        {t("family.attention")}
                      </span>
                    )}
                    {muted && <span className="patient-meta">{t("family.muted")}</span>}
                    <span className="patient-meta">{t("family.open")}</span>
                  </Link>
                  <label className="fam-mute">
                    <input
                      type="checkbox"
                      checked={muted}
                      onChange={(e) => {
                        setMuted(user?.id, p.id, e.target.checked);
                        setMutedTick((n) => n + 1);
                      }}
                    />
                    <span>{t(muted ? "family.unmute" : "family.mute")}</span>
                  </label>
                </li>
              );
            })}
          </ul>
          <p className="muted small">{t("family.mute.hint")}</p>
        </>
      )}
    </section>
  );
}
