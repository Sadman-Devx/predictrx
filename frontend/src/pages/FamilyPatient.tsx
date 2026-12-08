import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import "../styles/family.css";
import "../styles/v3.css";
import { useAuth } from "../auth/AuthContext";
import { FamilyTimelineStrip } from "../components/family/FamilyTimelineStrip";
import { Icon } from "../components/ui/Icon";
import { PageHeader } from "../components/ui/PageHeader";
import { SeverityBadge } from "../components/ui/SeverityBadge";
import { useFamilySummary, useFamilyTimeline } from "../hooks/useFamily";
import { useI18n, type Lang } from "../i18n";
import { formatWhen, paragraphs } from "../lib/format";
import { markSeen } from "../lib/familyPrefs";

const DHAKA = "Asia/Dhaka";

/** "8 Nov 2026, 21:53" in one named time zone. "" when the value is missing or the zone is unknown to this browser. */
function whenIn(value: string | null, zone: string, lang: Lang): string {
  if (!value) return "";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "";
  try {
    return new Intl.DateTimeFormat(lang === "bn" ? "bn-BD" : "en-GB", {
      day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: zone,
    }).format(d);
  } catch {
    return "";
  }
}

/**
 * Family view, step 2 (Day 9, NRB): the read-only latest summary of one shared patient.
 *
 * Plain language only: medicine NAMES (no strengths, no doses), the highest concern level, a short written summary.
 * It never says a medicine is safe, and it always tells the reader to talk to the doctor before changing anything.
 *
 * #9: the level and the written text now come from the real server fields (alert.level, alert.message_bn/en), and the
 * server's fixed "talk to your doctor" sentence (talk_to_doctor_bn/en) is shown in the language of the summary.
 */
export default function FamilyPatient() {
  const { t, lang } = useI18n();
  const { user } = useAuth();
  const { patientId } = useParams();
  const id = Number(patientId);
  const valid = Number.isInteger(id) && id > 0;

  // Hooks cannot be skipped, so an invalid id asks for patient 0, which the server answers with 404 ("gone").
  const { summary, state, retry } = useFamilySummary(valid ? id : 0);
  const { points, state: timelineState } = useFamilyTimeline(valid ? id : 0);
  const [chosen, setChosen] = useState<Lang | null>(null);

  // Opening the summary marks this update as seen on this device (clears the "new update" mark in the list).
  useEffect(() => {
    if (summary) markSeen(user?.id, summary.patient_id, summary.updated_at);
  }, [summary, user?.id]);

  const back = (
    <Link to="/family" className="back-link">
      <Icon name="arrow-left" size={18} />
      {t("family.back")}
    </Link>
  );

  if (state === "loading") {
    return (
      <section>
        {back}
        <p className="muted" role="status">{t("common.loading")}</p>
      </section>
    );
  }

  if (!valid || state === "gone") {
    return (
      <section>
        {back}
        <div className="card empty">
          <p role="alert">{t("family.gone")}</p>
        </div>
      </section>
    );
  }

  if (state === "error" || !summary) {
    return (
      <section>
        {back}
        <div className="card empty">
          <p className="alert" role="alert">{t("family.error")}</p>
          <button type="button" className="btn" onClick={retry}>{t("common.retry")}</button>
        </div>
      </section>
    );
  }

  const available: Lang[] = (["bn", "en"] as Lang[]).filter((l) => (l === "bn" ? summary.text_bn : summary.text_en) !== "");
  const preferred: Lang = chosen ?? lang;
  const shown: Lang | null = available.includes(preferred) ? preferred : available[0] ?? null;
  const body = shown ? (shown === "bn" ? summary.text_bn : summary.text_en) : "";
  // "Last reviewed" in two zones: the family member's own (profile, else this device) and Dhaka, where the doctor works.
  const localZone = user?.timezone || Intl.DateTimeFormat().resolvedOptions().timeZone || DHAKA;
  const localWhen = whenIn(summary.updated_at, localZone, lang) || formatWhen(summary.updated_at, lang);
  const dhakaWhen = whenIn(summary.updated_at, DHAKA, lang);
  const showDhaka = dhakaWhen !== "" && localZone !== DHAKA;

  // "Talk to your doctor": the language of the summary being read; the other language only if that one is missing.
  const talkLang: Lang = shown ?? lang;
  const otherLang: Lang = talkLang === "bn" ? "en" : "bn";
  const talkOf = (l: Lang) => (l === "bn" ? summary.talk_bn : summary.talk_en);
  const talkShownLang: Lang | null = talkOf(talkLang) ? talkLang : talkOf(otherLang) ? otherLang : null;
  const talk = talkShownLang ? talkOf(talkShownLang) : "";

  return (
    <section>
      {back}

      <PageHeader title={summary.patient_code || `#${summary.patient_id}`} subtitle={summary.relationship ? t("family.relationship", { r: summary.relationship }) : undefined} />

      <p className="family-readonly" role="note">{t("family.readOnly")}</p>

      <div className="card family-summary">
        <h2>{t("family.summary.title")}</h2>

        <div className="family-level">
          <span className="muted small">{t("family.severity.label")}</span>
          {summary.severity ? (
            <>
              <SeverityBadge severity={summary.severity} />
              <p className="muted small">{t("family.severity.note")}</p>
            </>
          ) : (
            <p className="muted">{t("family.severity.none")}</p>
          )}
        </div>

        {available.length > 1 && (
          <div className="chips" role="group" aria-label={t("pcard.lang.label")}>
            {available.map((l) => (
              <button key={l} type="button" className="chip" aria-pressed={shown === l} onClick={() => setChosen(l)}>
                {l === "bn" ? "বাংলা" : "English"}
              </button>
            ))}
          </div>
        )}

        {shown ? (
          <div className="pcard-body" lang={shown}>
            {paragraphs(body).map((p, i) => (
              <p key={i}>{p}</p>
            ))}
          </div>
        ) : (
          <p className="muted">{t("family.text.none")}</p>
        )}

        {shown && shown !== lang && available.length === 1 && (
          <p className="muted small">{t(shown === "bn" ? "pcard.onlyBn" : "pcard.onlyEn")}</p>
        )}
      </div>

      {/* Same generic entered more than once: a fixed notice from the server (generic name only). */}
      {summary.notices.length > 0 && (
        <div className="pcard-notes fam-notices" role="note">
          <h2>{t("family.notices.title")}</h2>
          <ul>
            {summary.notices.map((n, i) => {
              const shownLang: Lang = (lang === "bn" ? n.message_bn : n.message_en) ? lang : lang === "bn" ? "en" : "bn";
              return <li key={`${n.kind}-${i}`} lang={shownLang}>{shownLang === "bn" ? n.message_bn : n.message_en}</li>;
            })}
          </ul>
        </div>
      )}

      <div className="card fam-timeline">
        <h2>{t("family.timeline.title")}</h2>
        {timelineState === "loading" && <p className="muted small" role="status">{t("common.loading")}</p>}
        {timelineState === "error" && <p className="muted small">{t("family.timeline.error")}</p>}
        {timelineState === "ready" && points.length === 0 && <p className="muted">{t("family.timeline.empty")}</p>}
        {timelineState === "ready" && points.length > 0 && (
          <>
            <FamilyTimelineStrip points={points} />
            <p className="muted small">{t("family.timeline.note")}</p>
          </>
        )}
      </div>

      <div className="card fam-meds-card">
        <h2>{t("family.medicines.title")}</h2>
        {summary.medicines.length === 0 ? (
          <p className="muted">{t("family.medicines.none")}</p>
        ) : (
          <>
            <ul className="family-meds">
              {summary.medicines.map((name) => (
                <li key={name}>{name}</li>
              ))}
            </ul>
            <p className="muted small">{t("family.medicines.note")}</p>
          </>
        )}
      </div>

      <div className="pcard-notes" role="note">
        {talk && talkShownLang && <p lang={talkShownLang}>{talk}</p>}
        <p>{t("pcard.noDose")}</p>
      </div>

      {localWhen && (
        <div className="fam-times muted small">
          <p><strong>{t("family.lastReviewed")}</strong></p>
          <p>{t("family.lastReviewed.local", { zone: localZone, when: localWhen })}</p>
          {showDhaka && <p>{t("family.lastReviewed.dhaka", { when: dhakaWhen })}</p>}
        </div>
      )}

      <p className="muted small">
        {[
          summary.consent_granted_by ? t("family.consent", { who: summary.consent_granted_by }) : "",
          summary.disclaimer_version ? t("results.disclaimerVersion", { v: summary.disclaimer_version }) : "",
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
    </section>
  );
}
