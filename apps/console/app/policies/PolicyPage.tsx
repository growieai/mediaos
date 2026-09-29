import Link from "next/link";
import MarketingShell from "../marketing/MarketingShell";
import { legalIdentity, type Policy } from "./content";
import styles from "./policies.module.css";

export default function PolicyPage({ policy }: { policy: Policy }) {
  return <MarketingShell><div className={styles.main}>
    <header className={styles.header}><p className={styles.eyebrow}>MEDIA OS / TRUST & POLICIES</p><h1>{policy.title}</h1><p className={styles.summary}>{policy.summary}</p><p className={styles.meta}>Updated <time dateTime={legalIdentity.updated}>September 29, 2026</time> · Version {legalIdentity.version}</p></header>
    <div className={styles.layout}><aside className={styles.contents}><nav aria-label="On this page"><strong>On this page</strong>{policy.sections.map(section => <a key={section.id} href={`#${section.id}`}>{section.title.replace(/^\d+\. /, "")}</a>)}</nav><p>{legalIdentity.operator}<br/><a href={`mailto:${legalIdentity.email}`}>{legalIdentity.email}</a></p></aside>
      <article className={styles.article}>{policy.sections.map(section => <section key={section.id} id={section.id}><h2>{section.title}</h2>{section.paragraphs.map(paragraph => <p key={paragraph}>{paragraph}</p>)}{section.items && <ul>{section.items.map(item => <li key={item}>{item}</li>)}</ul>}</section>)}<div className={styles.related}><strong>Related policies</strong><p><Link href="/terms">Terms</Link> · <Link href="/privacy">Privacy</Link> · <Link href="/acceptable-use">Acceptable use</Link> · <Link href="/refunds">Billing & refunds</Link> · <Link href="/cookies">Cookies</Link> · <Link href="/security">Security</Link> · <Link href="/ai-disclosure">AI transparency</Link></p></div></article>
    </div>
  </div></MarketingShell>;
}
