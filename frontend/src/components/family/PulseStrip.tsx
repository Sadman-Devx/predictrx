import { useI18n } from "../../i18n";
import "../../styles/v3.css";

/**
 * A quiet strip between Dhaka and London: a dot travels from one end to the other, the way care reaches family far away.
 * Purely decorative (the group has one label). With `prefers-reduced-motion` the dot does not move; it sits in the middle
 * (see styles/v3.css). It carries no patient data.
 */
export function PulseStrip() {
  const { t } = useI18n();
  return (
    <div className="pulse-strip" role="img" aria-label={t("family.pulse.label")}>
      <span>{t("family.pulse.dhaka")}</span>
      <span className="pulse-track" aria-hidden="true">
        <span className="pulse-dot" />
      </span>
      <span>{t("family.pulse.london")}</span>
    </div>
  );
}
