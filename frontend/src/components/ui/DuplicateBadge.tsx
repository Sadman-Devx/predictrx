import { useI18n } from "../../i18n";
import "../../styles/v3.css";

/** Small square-stack icon: the SHAPE says "repeated", so the badge never relies on colour alone. */
export function StackIcon({ size = 14 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <rect x="8" y="8" width="13" height="13" rx="2" />
      <path d="M4 16V5a1 1 0 0 1 1-1h11" />
    </svg>
  );
}

/**
 * "Same medicine ×2": shown next to a row whose generic drug appears more than once in the list.
 * `possible` (an unverified brand link or a spelling match somewhere in the group): "Possible duplicate ×2".
 */
export function DuplicateBadge({ count, possible = false }: { count: number; possible?: boolean }) {
  const { t } = useI18n();
  return (
    <span className="dup-badge" title={t(possible ? "dup.badge.titlePossible" : "dup.badge.title", { count })}>
      <StackIcon />
      {t(possible ? "dup.badge.possible" : "dup.badge", { count })}
    </span>
  );
}
