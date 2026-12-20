import { useI18n, type MessageKey } from "../../i18n";
import type { DuplicateCertainty, DuplicateKind } from "../../lib/types";
import { StackIcon } from "../ui/DuplicateBadge";
import "../../styles/v3.css";

export interface DuplicateCardGroup {
  generic_name: string | null;
  /** Names exactly as entered (brand names, spellings). */
  entered_names: string[];
  count: number;
  /** Which kind(s) of repeat this is. Absent on an older server: then no kind line is shown. */
  kinds?: DuplicateKind[];
  /** `possible` = the brand match is not verified (or a spelling match): never worded as a fact. */
  certainty?: DuplicateCertainty;
}

// One fixed sentence per kind (docs/duplicate-therapy-rule-spec.md section 6). No dose, no strength value, no "safe".
const KIND_LINE: Record<DuplicateKind, MessageKey> = {
  same_entry: "dup.line.same_entry",
  different_brand: "dup.line.different_brand",
  different_strength: "dup.line.different_strength",
};

/**
 * "Same medicine, more than one name". The entered names (e.g. Napa, Ace) are chips that merge into ONE generic pill.
 * The wording is fixed: it says the entries are the same medicine and to check with the prescriber. It never says what to
 * do with a dose and it is not an interaction finding. Shape + icon + text carry the meaning, not colour.
 */
export function DuplicateCard({ groups }: { groups: DuplicateCardGroup[] }) {
  const { t } = useI18n();
  if (groups.length === 0) return null;
  // Any group that is only "possible" makes the whole card say "possible": one unverified link is enough.
  const possible = groups.some((g) => g.certainty === "possible");

  return (
    <section className="card dup-card" role="note" aria-labelledby="dup-card-title">
      <h2 id="dup-card-title" className="dup-card-title">
        <StackIcon size={20} />
        {t(possible ? "dup.card.titlePossible" : "dup.card.title")}
      </h2>
      <p>{t(possible ? "dup.card.textPossible" : "dup.card.text")}</p>

      <ul className="dup-groups">
        {groups.map((g, i) => {
          const generic = g.generic_name?.trim() || t("dup.card.noGeneric");
          const names = g.entered_names.length ? g.entered_names : [generic];
          return (
            <li
              key={`${generic}-${i}`}
              className="dup-group"
              aria-label={t("dup.card.groupLabel", { names: names.join(", "), generic, count: g.count })}
            >
              <span className="dup-group-label muted small">{t("dup.card.entered")}</span>
              <span className="dup-chips">
                {names.map((n) => (
                  <span key={n} className="dup-chip">{n}</span>
                ))}
              </span>
              <svg className="dup-merge" width="28" height="16" viewBox="0 0 28 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
                <path d="M2 3c8 0 8 5 14 5M2 13c8 0 8-5 14-5M16 8h10M22 4l4 4-4 4" />
              </svg>
              <span className="dup-generic">{generic}</span>
              <span className="muted small">{t("dup.card.entries", { count: g.count })}</span>
              {g.certainty === "possible" && <p className="dup-line">{t("dup.line.possible", { generic })}</p>}
              {g.certainty === "confirmed" &&
                (g.kinds ?? []).map((k) => <p key={k} className="dup-line">{t(KIND_LINE[k], { generic })}</p>)}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
