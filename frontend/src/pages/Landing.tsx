import { useEffect, useRef, useState, type RefObject } from "react";
import { Link } from "react-router-dom";
import { HeroNetwork } from "../components/landing/HeroNetwork";
import { BrandMark } from "../components/ui/BrandMark";
import { DisclaimerStrip } from "../components/ui/DisclaimerStrip";
import { Icon, type IconName } from "../components/ui/Icon";
import { LanguageToggle } from "../components/ui/LanguageToggle";
import { useI18n, type MessageKey } from "../i18n";
import "../styles/landing.css";

interface TextItem {
  title: MessageKey;
  text: MessageKey;
}
interface IconItem extends TextItem {
  icon: IconName;
}

const PILLARS: IconItem[] = [
  { icon: "shield-check", title: "landing.why.p1.t", text: "landing.why.p1.d" },
  { icon: "info", title: "landing.why.p2.t", text: "landing.why.p2.d" },
  { icon: "shield-off", title: "landing.why.p3.t", text: "landing.why.p3.d" },
];

const STEPS: TextItem[] = [
  { title: "landing.how.s1.t", text: "landing.how.s1.d" },
  { title: "landing.how.s2.t", text: "landing.how.s2.d" },
  { title: "landing.how.s3.t", text: "landing.how.s3.d" },
  { title: "landing.how.s4.t", text: "landing.how.s4.d" },
  { title: "landing.how.s5.t", text: "landing.how.s5.d" },
];

const FEATURES: IconItem[] = [
  { icon: "scan", title: "landing.features.scan.t", text: "landing.features.scan.d" },
  { icon: "analyses", title: "landing.features.analysis.t", text: "landing.features.analysis.d" },
  { icon: "dashboard", title: "landing.features.twin.t", text: "landing.features.twin.d" },
  { icon: "search", title: "landing.features.quick.t", text: "landing.features.quick.d" },
  { icon: "heart", title: "landing.features.family.t", text: "landing.features.family.d" },
  { icon: "list", title: "landing.features.audit.t", text: "landing.features.audit.d" },
];

const ROLES: IconItem[] = [
  { icon: "patients", title: "auth.role.doctor", text: "landing.roles.doctor.d" },
  { icon: "search", title: "auth.role.pharmacist", text: "landing.roles.pharmacist.d" },
  { icon: "heart", title: "auth.role.family", text: "landing.roles.family.d" },
];

const SAMPLE_FIELDS: { icon: IconName; title: MessageKey; text: MessageKey }[] = [
  { icon: "info", title: "landing.sample.f1.t", text: "landing.sample.f1.d" },
  { icon: "shield-check", title: "landing.sample.f2.t", text: "landing.sample.f2.d" },
  { icon: "patients", title: "landing.sample.f3.t", text: "landing.sample.f3.d" },
];

// Every line below reuses a statement the Trust Center already makes (rule.md: no claim without a basis).
const GUARANTEES: MessageKey[] = [
  "trust.guard.evidence",
  "trust.guard.verifier",
  "trust.guard.norecord",
  "trust.guard.dosing",
  "trust.guard.pii",
  "trust.guard.audit",
];
const LIMITS: MessageKey[] = ["trust.limit.coverage", "trust.limit.labs", "trust.limit.synthetic"];

// Checked against README "Architecture" and "Technology", backend/requirements/*.txt, frontend/package.json and the docker-compose files.
// Chip strings are "a|b|c": one chip per name. All text, including product names, lives in i18n.
const chips = (v: string) => v.split("|");


// Header links, in the same top-to-bottom order as the sections on the page ("top" is the page itself).
const NAV: { id: string; label: MessageKey }[] = [
  { id: "top", label: "landing.nav.home" },
  { id: "how", label: "landing.nav.how" },
  { id: "features", label: "landing.nav.features" },
  { id: "tech", label: "landing.nav.tech" },
  { id: "trust", label: "landing.nav.trust" },
];

/** Must match the breakpoint in landing.css (inline links above it, a menu button below it). */
const WIDE_QUERY = "(min-width: 1101px)";

/**
 * The id of the section the reader is in: the last one whose top edge has passed a line about 40% of the way
 * down the window (never higher than 160px), so the highlight follows what fills the screen, not what just left it.
 */
function useActiveSection(ids: readonly string[]): string {
  const [active, setActive] = useState(ids[0] ?? "");
  useEffect(() => {
    let frame = 0;
    const update = () => {
      frame = 0;
      const line = Math.max(160, window.innerHeight * 0.4);
      let current = ids[0] ?? "";
      for (const id of ids.slice(1)) {
        const el = document.getElementById(id);
        if (el && el.getBoundingClientRect().top <= line) current = id;
      }
      const atEnd = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
      if (atEnd && window.scrollY > 0) current = ids[ids.length - 1] ?? current;
      setActive(current);
    };
    const onScroll = () => {
      if (!frame) frame = window.requestAnimationFrame(update);
    };
    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      if (frame) window.cancelAnimationFrame(frame);
    };
  }, [ids.join("|")]);
  return active;
}

/** True once the page has been scrolled a little: the floating capsule then settles into a full-width bar. */
/**
 * One rAF-throttled scroll listener for the header:
 *  - docked: past the top, the capsule becomes a full-width bar
 *  - progress: 0..1 of the page scrolled, written to a CSS variable on `progressRef` (no re-render per frame)
 */
function useHeaderScroll(progressRef: RefObject<HTMLDivElement | null>, after = 24): boolean {
  const [docked, setDocked] = useState(false);
  useEffect(() => {
    let frame = 0;
    const update = () => {
      frame = 0;
      const y = window.scrollY;
      const max = document.documentElement.scrollHeight - window.innerHeight;
      progressRef.current?.style.setProperty("--lp-progress", String(max > 0 ? Math.min(1, Math.max(0, y / max)) : 0));
      setDocked(y > after);
    };
    const onScroll = () => {
      if (!frame) frame = window.requestAnimationFrame(update);
    };
    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      if (frame) window.cancelAnimationFrame(frame);
    };
  }, [after, progressRef]);
  return docked;
}

function ArchNode({ title, tech, text }: { title: MessageKey; tech: MessageKey; text: MessageKey }) {
  const { t } = useI18n();
  return (
    <div className="card lp-arch-node">
      <h3>{t(title)}</h3>
      <ul className="lp-chips">
        {chips(t(tech)).map((n) => (
          <li key={n}>{n}</li>
        ))}
      </ul>
      <p>{t(text)}</p>
    </div>
  );
}

function ArchLink({ label }: { label: MessageKey }) {
  const { t } = useI18n();
  return (
    <div className="lp-arch-link" aria-hidden="true">
      <span>{t(label)}</span>
      <i>→</i>
    </div>
  );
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

/** Route: "/" for a visitor who is not signed in. Public, static, no API calls. */
export default function Landing() {
  const { t } = useI18n();
  const active = useActiveSection(NAV.map((n) => n.id));
  const [menuOpen, setMenuOpen] = useState(false);
  const progressRef = useRef<HTMLDivElement>(null);
  const docked = useHeaderScroll(progressRef);
  const burgerRef = useRef<HTMLButtonElement>(null);

  // Wide screens show the links inline, so a menu left open on a narrow screen must not stay "open" after a resize.
  useEffect(() => {
    const wide = window.matchMedia(WIDE_QUERY);
    const onChange = () => {
      if (wide.matches) setMenuOpen(false);
    };
    wide.addEventListener("change", onChange);
    return () => wide.removeEventListener("change", onChange);
  }, []);

  const closeMenu = () => setMenuOpen(false);

  return (
    <div className="lp" id="top">
      <a href="#main" className="skip-link">{t("nav.skip")}</a>

      <header
        className={`lp-header${docked ? " is-docked" : ""}`}
        onKeyDown={(e) => {
          if (e.key === "Escape" && menuOpen) {
            setMenuOpen(false);
            burgerRef.current?.focus();
          }
        }}
      >
        <div className="lp-wrap">
          <div className="lp-bar">
            <Brand />
            <nav
              id="lp-menu"
              className={`lp-nav${menuOpen ? " is-open" : ""}`}
              aria-label={t("landing.nav.label")}
            >
              {NAV.map((n) => (
                <a
                  key={n.id}
                  href={`#${n.id}`}
                  aria-current={active === n.id ? "location" : undefined}
                  onClick={closeMenu}
                >
                  {t(n.label)}
                </a>
              ))}
              <Link to="/login" className="btn lp-nav-login" onClick={closeMenu}>
                {t("landing.hero.cta")}
              </Link>
            </nav>
            <div className="lp-actions">
              <LanguageToggle />
              <Link to="/login" className="btn secondary lp-login">{t("landing.nav.login")}</Link>
              <button
                ref={burgerRef}
                type="button"
                className="lp-burger"
                aria-expanded={menuOpen}
                aria-controls="lp-menu"
                aria-label={t(menuOpen ? "landing.nav.close" : "landing.nav.open")}
                onClick={() => setMenuOpen((v) => !v)}
              >
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
                  {menuOpen ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}
                </svg>
              </button>
            </div>
          </div>
        </div>
      </header>
      <div ref={progressRef} className={`lp-progress${docked ? " is-low" : ""}`} aria-hidden="true" />

      <main id="main" tabIndex={-1}>
        <div className="lp-wrap lp-disclaimer">
          <DisclaimerStrip />
        </div>

        {/* Hero */}
        <div className="lp-hero-bg">
          <HeroNetwork />
          <section className="lp-hero lp-wrap" aria-labelledby="lp-hero-title">
            <div className="lp-hero-text">
              <span className="lp-eyebrow">{t("landing.hero.eyebrow")}</span>
              <h1 id="lp-hero-title">{t("landing.hero.title")}</h1>
              <p className="lp-lead">{t("landing.hero.lead")}</p>
              <div className="lp-hero-actions">
                <Link to="/login" className="btn">{t("landing.hero.cta")}</Link>
                <a href="#how" className="btn secondary">{t("landing.hero.how")}</a>
              </div>
              <p className="muted small lp-hero-note">{t("trust.limit.synthetic")}</p>
            </div>

            <aside className="card lp-sample" aria-label={t("landing.sample.title")}>
              <div className="lp-sample-head">
                <strong>{t("landing.sample.title")}</strong>
                <span className="demo-badge">{t("landing.sample.tag")}</span>
              </div>
              <p className="lp-sample-pair">{t("landing.sample.pair")}</p>
              <div className="lp-sample-sev">
                <span className="pill tone-neutral">
                  <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true" focusable="false">
                    <path d="M5 0l5 5-5 5-5-5z" fill="currentColor" />
                  </svg>
                  {t("landing.sample.unknown")}
                </span>
                <span className="muted small">{t("landing.sample.hint")}</span>
              </div>
              <ul className="lp-sample-list">
                {SAMPLE_FIELDS.map((f) => (
                  <li key={f.title}>
                    <span className="lp-ico"><Icon name={f.icon} /></span>
                    <span>
                      <strong>{t(f.title)}</strong>
                      <span className="muted lp-block">{t(f.text)}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </aside>
          </section>
        </div>

        {/* Principles */}
        <section className="lp-section lp-alt" aria-labelledby="lp-why-title">
          <div className="lp-wrap">
            <div className="lp-head">
              <h2 id="lp-why-title">{t("landing.why.title")}</h2>
              <p>{t("landing.why.sub")}</p>
            </div>
            <div className="lp-grid">
              {PILLARS.map((p) => (
                <div className="card lp-card" key={p.title}>
                  <span className="lp-ico"><Icon name={p.icon} /></span>
                  <h3>{t(p.title)}</h3>
                  <p>{t(p.text)}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* How it works */}
        <section className="lp-section" id="how" aria-labelledby="lp-how-title">
          <div className="lp-wrap">
            <div className="lp-head">
              <h2 id="lp-how-title">{t("landing.how.title")}</h2>
              <p>{t("landing.how.sub")}</p>
            </div>
            <ol className="lp-steps">
              {STEPS.map((s) => (
                <li className="card lp-step" key={s.title}>
                  <h3>{t(s.title)}</h3>
                  <p>{t(s.text)}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Features */}
        <section className="lp-section lp-alt" id="features" aria-labelledby="lp-features-title">
          <div className="lp-wrap">
            <div className="lp-head">
              <h2 id="lp-features-title">{t("landing.features.title")}</h2>
              <p>{t("landing.features.sub")}</p>
            </div>
            <div className="lp-grid">
              {FEATURES.map((f) => (
                <div className="card lp-card" key={f.title}>
                  <span className="lp-ico"><Icon name={f.icon} /></span>
                  <h3>{t(f.title)}</h3>
                  <p>{t(f.text)}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Roles */}
        <section className="lp-section" aria-labelledby="lp-roles-title">
          <div className="lp-wrap">
            <div className="lp-head">
              <h2 id="lp-roles-title">{t("landing.roles.title")}</h2>
              <p>{t("landing.roles.sub")}</p>
            </div>
            <div className="lp-grid">
              {ROLES.map((r) => (
                <div className="card lp-card" key={r.title}>
                  <span className="lp-ico"><Icon name={r.icon} /></span>
                  <h3>{t(r.title)}</h3>
                  <p>{t(r.text)}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Technology */}
        <section className="lp-section lp-alt" id="tech" aria-labelledby="lp-tech-title">
          <div className="lp-wrap">
            <div className="lp-head">
              <h2 id="lp-tech-title">{t("landing.tech.title")}</h2>
              <p>{t("landing.tech.sub")}</p>
            </div>
            <div className="lp-arch" role="group" aria-label={t("landing.arch.aria")}>
              <div className="lp-arch-flow">
                <ArchNode title="landing.arch.browser.t" tech="landing.arch.browser.tech" text="landing.arch.browser.d" />
                <ArchLink label="landing.arch.link.rest" />
                <ArchNode title="landing.arch.api.t" tech="landing.arch.api.tech" text="landing.arch.api.d" />
                <ArchLink label="landing.arch.link.queue" />
                <ArchNode title="landing.arch.work.t" tech="landing.arch.work.tech" text="landing.arch.work.d" />
              </div>
              <div className="lp-arch-down" aria-hidden="true">↓</div>
              <div className="card lp-arch-pipe">
                <div className="lp-arch-pipehead">
                  <h3>{t("landing.arch.pipe.t")}</h3>
                  <ul className="lp-chips">
                    {chips(t("landing.arch.pipe.tech")).map((n) => (
                      <li key={n}>{n}</li>
                    ))}
                  </ul>
                </div>
                <ol className="lp-arch-steps">
                  {chips(t("landing.arch.pipe.steps")).map((n) => (
                    <li key={n}>{n}</li>
                  ))}
                </ol>
                <p>{t("landing.arch.pipe.d")}</p>
              </div>
              <p className="lp-arch-uses">
                <span aria-hidden="true">↓ </span>
                {t("landing.arch.uses")}
              </p>
              <div className="lp-arch-base">
                <ArchNode title="landing.arch.db.t" tech="landing.arch.db.tech" text="landing.arch.db.d" />
                <ArchNode title="landing.arch.mcp.t" tech="landing.arch.mcp.tech" text="landing.arch.mcp.d" />
                <ArchNode title="landing.arch.ai.t" tech="landing.arch.ai.tech" text="landing.arch.ai.d" />
              </div>
              <p className="muted small lp-arch-deploy">{t("landing.arch.deploy")}</p>
            </div>
            <p className="muted lp-tech-note">{t("landing.tech.note")}</p>
          </div>
        </section>

        {/* Trust: what it does, and what it cannot */}
        <section className="lp-section" id="trust" aria-labelledby="lp-trust-title">
          <div className="lp-wrap">
            <div className="lp-head">
              <h2 id="lp-trust-title">{t("landing.trust.title")}</h2>
              <p>{t("landing.trust.sub")}</p>
            </div>
            <div className="lp-two">
              <div className="card">
                <h3 className="lp-list-title">{t("trust.guard.title")}</h3>
                <ul className="lp-list lp-list-do">
                  {GUARANTEES.map((k) => (
                    <li key={k}>{t(k)}</li>
                  ))}
                </ul>
              </div>
              <div className="card">
                <h3 className="lp-list-title">{t("trust.limit.title")}</h3>
                <ul className="lp-list lp-list-dont">
                  {LIMITS.map((k) => (
                    <li key={k}>{t(k)}</li>
                  ))}
                </ul>
                <p className="muted small lp-more">{t("landing.trust.more")}</p>
              </div>
            </div>
          </div>
        </section>

        {/* Call to action */}
        <section className="lp-band" aria-labelledby="lp-cta-title">
          <div className="lp-wrap lp-band-in">
            <h2 id="lp-cta-title">{t("landing.cta.title")}</h2>
            <p>{t("login.privacy")}</p>
            <Link to="/login" className="btn">{t("landing.cta.button")}</Link>
          </div>
        </section>
      </main>

      <footer className="lp-footer">
        <div className="lp-wrap lp-footer-in">
          <Brand />
          <p className="muted small lp-footer-tag">{t("app.tagline")}</p>
          <p className="muted small lp-footer-copy">
            {t("landing.footer.rights", { year: new Date().getFullYear(), name: t("app.name") })}
          </p>
        </div>
      </footer>
    </div>
  );
}
