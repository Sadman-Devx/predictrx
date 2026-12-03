import { useEffect, useRef, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../../auth/AuthContext";
import { useI18n, type MessageKey } from "../../i18n";
import type { Role } from "../../lib/types";
import { BrandMark } from "../ui/BrandMark";
import { DemoBadge } from "../ui/DemoBadge";
import { DisclaimerStrip } from "../ui/DisclaimerStrip";
import { ErrorBoundary } from "../ui/ErrorBoundary";
import { Icon, type IconName } from "../ui/Icon";
import { LanguageToggle } from "../ui/LanguageToggle";
import { NotificationBell } from "./NotificationBell";

interface NavItem {
  to: string;
  key: MessageKey;
  icon: IconName;
  /** Exact match only (the dashboard at "/"). */
  end?: boolean;
  /** Extra path prefixes that keep this item highlighted (the new-analysis flow spans several screens). */
  also?: string[];
  /** Roles that see this item. The server is the real gate; this only keeps people from seeing screens that are not theirs. */
  roles: Role[];
}

const STAFF: Role[] = ["doctor", "pharmacist", "admin"];

// Main navigation for clinicians; a family member (Day 9) sees only "Family".
const NAV: NavItem[] = [
  { to: "/", key: "nav.dashboard", icon: "dashboard", end: true, roles: STAFF },
  { to: "/patients", key: "nav.patients", icon: "patients", roles: STAFF },
  { to: "/scan", key: "nav.scan", icon: "scan", also: ["/medications", "/review"], roles: STAFF },
  { to: "/quick-check", key: "nav.quickcheck", icon: "search", roles: STAFF },
  { to: "/analysis", key: "nav.analysis", icon: "analyses", roles: STAFF },
  { to: "/follow-ups", key: "nav.followups", icon: "shield-check", roles: ["doctor", "pharmacist"] },
  { to: "/review-queue", key: "nav.reviewqueue", icon: "list", roles: ["doctor", "pharmacist"] },
  { to: "/evaluation", key: "nav.evaluation", icon: "analyses", roles: ["admin"] },
  { to: "/family", key: "nav.family", icon: "heart", roles: ["family"] },
  { to: "/trust", key: "nav.trust", icon: "info", roles: [...STAFF, "family"] },
];

function isActive(item: NavItem, pathname: string): boolean {
  if (item.end) return pathname === item.to;
  return [item.to, ...(item.also ?? [])].some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

function initials(name: string): string {
  const parts = name.replace(/\./g, " ").trim().split(/\s+/).filter(Boolean);
  const letters = parts.slice(0, 2).map((p) => Array.from(p)[0] ?? "");
  return letters.join("").toUpperCase() || "?";
}

function Brand() {
  const { t } = useI18n();
  const name = t("app.name");
  const accent = name.endsWith("Rx");
  return (
    <Link to="/" className="brand">
      <span className="brand-mark"><BrandMark size={36} /></span>
      <span className="brand-name">
        {accent ? name.slice(0, -2) : name}
        {accent && <span className="brand-accent">Rx</span>}
      </span>
    </Link>
  );
}

export function AppShell() {
  const { t } = useI18n();
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();

  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  // Close the account menu on outside click, Escape, or route change.
  useEffect(() => {
    if (!menuOpen) return;
    function onDown(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setMenuOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [menuOpen]);

  useEffect(() => {
    setMenuOpen(false);
  }, [pathname]);

  async function onLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  const displayName = user?.display_name || user?.email || "";
  const items = NAV.filter((n) => !!user && n.roles.includes(user.role));

  return (
    <div className="shell">
      <a href="#main" className="skip-link">{t("nav.skip")}</a>

      <aside className="sidebar">
        <Brand />
        <nav className="side-nav" aria-label={t("shell.nav.label")}>
          {items.map((n) => {
            const active = isActive(n, pathname);
            return (
              <Link key={n.to} to={n.to} className="nav-item" aria-current={active ? "page" : undefined}>
                <Icon name={n.icon} />
                <span>{t(n.key)}</span>
              </Link>
            );
          })}
        </nav>
        <p className="side-foot">{t("shell.footer")}</p>
      </aside>

      <div className="shell-main">
        <header className="topbar">
          <DemoBadge />
          <div className="topbar-right">
            <LanguageToggle />
            <NotificationBell />
            <div className="user-menu" ref={menuRef}>
              <button
                type="button"
                className="avatar"
                aria-expanded={menuOpen}
                aria-controls="account-menu"
                aria-label={`${t("shell.account")}: ${displayName}`}
                onClick={() => setMenuOpen((v) => !v)}
              >
                {initials(displayName)}
              </button>
              {menuOpen && (
                <div id="account-menu" className="menu-pop">
                  <p className="menu-name">{displayName}</p>
                  {user?.display_name && user.email && <p className="menu-email muted small">{user.email}</p>}
                  <Link to="/profile" className="btn secondary block">{t("nav.profile")}</Link>
                  <button type="button" className="btn secondary block" onClick={onLogout}>
                    <Icon name="log-out" size={18} />
                    {t("nav.logout")}
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* A screen that throws shows a clear message, not a blank page. Keyed by the address so moving on clears it. */}
        <main id="main" className="main">
          <ErrorBoundary key={pathname}>
            <Outlet />
          </ErrorBoundary>
        </main>

        {/* Persistent on every screen: results pages must never lose the disclaimer. */}
        <DisclaimerStrip />
      </div>
    </div>
  );
}