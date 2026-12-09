import { useI18n } from "../../i18n";
import { StackIcon } from "../ui/DuplicateBadge";
import "../../styles/v3.css";

export interface DuplicateCardGroup {
  generic_name: string | null;
  /** Names exactly as entered (brand names, spellings). */
  entered_names: string[];
  count: number;
}

/**
 * "Same medicine, more than one name". The entered names (e.g. Napa, Ace) are chips that merge into ONE generic pill.
 * The wording is fixed: it says the entries are the same medicine and to check with the prescriber. It never says what to
 * do with a dose and it is not an interaction finding. Shape + icon + text carry the meaning, not colour.
 */
export function DuplicateCard({ groups }: { groups: DuplicateCardGroup[] }) {
  const { t } = useI18n();
  if (groups.length === 0) return null;

  return (
    <section className="card dup-card" role="note" aria-labelledby="dup-card-title">
      <h2 id="dup-card-title" className="dup-card-title">
        <StackIcon size={20} />
        {t("dup.card.title")}
      </h2>
      <p>{t("dup.card.text")}</p>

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
            </li>
          );
        })}
      </ul>
    </section>
  );
}
