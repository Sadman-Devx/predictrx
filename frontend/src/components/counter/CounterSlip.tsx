import { translate, type Lang } from "../../i18n";
import type { CounterResult } from "../../lib/quickCheck";
import "../../styles/v3.css";

const LANGS: Lang[] = ["bn", "en"];

function genericNames(result: CounterResult): string[] {
  const names = new Map<number, string>();
  for (const p of result.pairs) {
    names.set(p.drug_a.id, p.drug_a.generic_name);
    names.set(p.drug_b.id, p.drug_b.generic_name);
  }
  for (const p of result.no_record) {
    names.set(p.drug_a.id, p.drug_a.generic_name);
    names.set(p.drug_b.id, p.drug_b.generic_name);
  }
  for (const d of result.duplicates) if (d.generic_name) names.set(d.drug_id, d.generic_name);
  return [...names.values()].sort((a, b) => a.localeCompare(b));
}

/**
 * The printed slip (task F2.4). Hidden on screen; `@media print` shows ONLY this block.
 * Bangla and English together, generic names only, the standard "no record is not safe" sentence and the disclaimer.
 * It carries no dose, no frequency, no customer or patient name, and no advice to start / stop / change anything.
 */
export function CounterSlip({ result }: { result: CounterResult }) {
  const names = genericNames(result);
  const date = new Date();

  return (
    <div className="qc-slip" aria-hidden="true">
      {LANGS.map((lang) => {
        const t = (key: Parameters<typeof translate>[1], vars?: Record<string, string | number>) => translate(lang, key, vars);
        return (
          <section key={lang} lang={lang}>
            <h1>{t("slip.title")}</h1>
            <p>{t("slip.date", { date: new Intl.DateTimeFormat(lang === "bn" ? "bn-BD" : "en-GB", { dateStyle: "medium", timeStyle: "short" }).format(date) })}</p>

            <h2>{t("slip.medicines")}</h2>
            <ul>{names.map((n) => <li key={n}>{n}</li>)}</ul>

            {result.duplicates.length > 0 && (
              <>
                <h2>{t(result.duplicates.some((d) => d.certainty === "possible") ? "slip.duplicatePossible" : "slip.duplicate")}</h2>
                <ul>
                  {result.duplicates.map((d) => (
                    <li key={d.drug_id}>{d.generic_name ?? t("dup.card.noGeneric")} ({t("dup.card.entries", { count: d.count })})</li>
                  ))}
                </ul>
              </>
            )}

            <h2>{t("slip.pairs")}</h2>
            {result.pairs.length > 0 ? (
              <ul>
                {result.pairs.map((p) => (
                  <li key={`${p.drug_a.id}-${p.drug_b.id}`}>
                    {p.drug_a.generic_name} + {p.drug_b.generic_name} — {t(`severity.${p.severity}`)}
                  </li>
                ))}
              </ul>
            ) : null}
            {result.no_record.length > 0 && <p>{t("slip.noRecord")}</p>}

            {result.not_checked.length > 0 && (
              <>
                <h2>{t("slip.notChecked")}</h2>
                <ul>{result.not_checked.map((n) => <li key={n.index}>{n.typed || "—"}</li>)}</ul>
              </>
            )}

            <p className="qc-slip-foot">{t("slip.footer")} {t("slip.disclaimer")}</p>
          </section>
        );
      })}
    </div>
  );
}
