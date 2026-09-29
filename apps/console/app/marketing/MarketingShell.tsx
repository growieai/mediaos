import type { ReactNode } from "react";
import styles from "./marketing.module.css";

export function Arrow({ diagonal = false }: { diagonal?: boolean }) {
  return <svg width="19" height="19" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d={diagonal ? "M6 18 18 6M6 6h12v12" : "M4 12h15m-6-6 6 6-6 6"} stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>;
}

export function Brand() {
  return <a className={styles.brand} href="/" aria-label="Media OS home"><span className={styles.brandMark} aria-hidden="true"><i /><i /><i /></span><span>media<span className={styles.brandLight}>os</span><b>.</b></span></a>;
}

const footerLinks = [
  ["/privacy", "Privacy"], ["/terms", "Terms"], ["/acceptable-use", "Acceptable use"],
  ["/refunds", "Refunds"], ["/cookies", "Cookies"], ["/security", "Security"], ["/ai-disclosure", "AI disclosure"],
] as const;

export default function MarketingShell({ children, active }: { children: ReactNode; active?: "product" | "pricing" }) {
  return <div className={styles.site}>
    <a className={styles.skipLink} href="#main-content">Skip to content</a>
    <header className={styles.header}>
      <div className={styles.headerInner}>
        <Brand />
        <nav className={styles.desktopNav} aria-label="Main navigation">
          <a href="/#how-it-works" aria-current={active === "product" ? "page" : undefined}>The platform</a>
          <a href="/#your-team">Your AI team</a>
          <a href="/pricing" aria-current={active === "pricing" ? "page" : undefined}>Pricing</a>
        </nav>
        <a className={styles.headerLogin} href="/login">Sign in <Arrow diagonal /></a>
        <details className={styles.mobileMenu}>
          <summary aria-label="Open navigation"><span /><span /><span /></summary>
          <nav aria-label="Mobile navigation">
            <a href="/#how-it-works">The platform</a><a href="/#your-team">Your AI team</a><a href="/pricing">Pricing</a><a href="/login">Sign in <Arrow /></a>
          </nav>
        </details>
      </div>
    </header>
    <main id="main-content" tabIndex={-1}>{children}</main>
    <footer className={styles.footer}>
      <div className={styles.footerTop}>
        <div className={styles.footerIntro}><Brand /><p>Your brand. Your AI influencer.<br />A team behind your digital presence.</p></div>
        <div><h2>Explore</h2><a href="/#how-it-works">The platform</a><a href="/#your-team">Your AI team</a><a href="/pricing">Pricing</a><a href="/login">Sign in</a></div>
        <div><h2>Trust & policies</h2>{footerLinks.slice(0, 4).map(([href, label]) => <a key={href} href={href}>{label}</a>)}</div>
        <div><h2>Get in touch</h2><a href="mailto:info@techizta.com">info@techizta.com <Arrow diagonal /></a><p>Access, support & privacy inquiries</p>{footerLinks.slice(4).map(([href, label]) => <a key={href} href={href}>{label}</a>)}</div>
      </div>
      <div className={styles.footerBottom}><span>© {new Date().getUTCFullYear()} Techizta Services Private Limited</span><span>Media OS · Invitation-only early access</span></div>
    </footer>
  </div>;
}
