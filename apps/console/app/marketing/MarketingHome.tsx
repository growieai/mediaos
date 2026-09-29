import MarketingShell, { Arrow } from "./MarketingShell";
import styles from "./marketing.module.css";

function Spark() {
  return <svg width="25" height="25" viewBox="0 0 32 32" fill="none" aria-hidden="true"><path d="m16 2 3.5 10.5L30 16l-10.5 3.5L16 30l-3.5-10.5L2 16l10.5-3.5L16 2Z" stroke="currentColor" strokeWidth="1.3" /></svg>;
}

function Check() {
  return <svg width="16" height="16" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="m4 10 4 4 8-8" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" /></svg>;
}

function ContentIllustration() {
  return <figure className={styles.heroIllustration} aria-label="Illustration of a creator’s editorial workspace and carousel concept">
    <div className={styles.illustrationTop}><span><i /> YOUR CREATIVE OPERATING SYSTEM</span><span>01 / IDEAS INTO STORIES</span></div>
    <div className={styles.orbit} aria-hidden="true" />
    <div className={styles.briefNote}><span className={styles.noteIcon}><Spark /></span><div><small>THE DIRECTION</small><strong>Make the everyday<br />worth a second look.</strong></div></div>
    <div className={`${styles.editorialCard} ${styles.backCard}`}><div className={styles.cardTop}><span>THE LOCAL EDIT</span><span>02</span></div><p>Small details.<br /><em>Big stories.</em></p><div className={styles.cardSun} aria-hidden="true" /><div className={styles.cardBottom}><span>A FRESH POINT OF VIEW</span><Arrow diagonal /></div></div>
    <div className={`${styles.editorialCard} ${styles.frontCard}`}><div className={styles.cardTop}><span>THE LOCAL EDIT</span><span>01</span></div><span className={styles.cardCategory}>CURIOSITY LOOKS GOOD ON YOU</span><p>Look<br />a little<br /><em>closer.</em></p><div className={styles.cardFlower} aria-hidden="true"><i /><i /><i /><i /><i /></div><div className={styles.cardBottom}><span>AN ILLUSTRATIVE CREATIVE CONCEPT</span><Arrow diagonal /></div></div>
    <div className={styles.reviewNote}><span className={styles.checkCircle}><Check /></span><div><strong>Your voice. Your call.</strong><small>Review before anything goes live.</small></div></div>
    <figcaption>Design illustration · not a generated result or published post</figcaption>
  </figure>;
}

const roles = [
  { number: "01", title: "Supervisor", purpose: "Keeps the team on mission.", detail: "Assigns bounded work, tracks outcomes and asks for your decision when a dependency is missing.", tag: "Direction & coordination" },
  { number: "02", title: "Researcher", purpose: "Finds the story behind the idea.", detail: "Captures supported official sources and preserves the evidence behind each factual claim.", tag: "Sources & evidence" },
  { number: "03", title: "Editor", purpose: "Decides what deserves attention.", detail: "Matches a verified opportunity to your audience, editorial mission and content history.", tag: "Relevance & story angle" },
  { number: "04", title: "Validator", purpose: "Checks independently.", detail: "Blocks unsupported claims and stale evidence. A failed check cannot be waved through by another agent.", tag: "Evidence & quality" },
  { number: "05", title: "Writer", purpose: "Turns a brief into a draft.", detail: "Works within your influencer’s voice, allowed facts, disclosure rules and content constraints.", tag: "Voice & content" },
  { number: "06", title: "Designer", purpose: "Makes content fit the destination.", detail: "Renders supported carousel layouts and checks dimensions, readability and required disclosures.", tag: "Format & visual checks" },
  { number: "07", title: "Publisher", purpose: "Respects the final handoff.", detail: "Requires a supported connection and authorization for the exact post. Live social activation is pending.", tag: "Guarded delivery" },
  { number: "08", title: "Analyst", purpose: "Keeps results in context.", detail: "Records observations and compares available metrics. Connected platform insights require activation.", tag: "Measurement & learning" },
];

const questions = [
  { question: "Is Media OS fully autonomous?", answer: "It is an agent-led workspace with deliberate checkpoints. Agents can research supported sources, recommend stories and prepare drafts. You retain control over approvals and publishing. Continuous scheduling and wider source coverage are still being developed." },
  { question: "Can I create more than one influencer?", answer: "The workspace supports multiple influencers, with their own missions, voices, audiences and content categories. Final customer pricing and allowances are being evaluated before paid enrollment opens." },
  { question: "Can it research any topic or country?", answer: "You can define different categories and editorial directions. Automated official-source research currently covers configured Spanish business opportunities through BDNS and BOE. When reliable source coverage is missing, the team asks for a source or a decision instead of inventing research." },
  { question: "Can I connect my social accounts and publish now?", answer: "The Instagram carousel integration is prepared behind account, provider and approval checks. Live activation is pending. Publishing to other networks and video publishing are still on the roadmap. A format preview does not mean a platform connection is available." },
  { question: "What about AI video and talking influencers?", answer: "Voice and video provider integrations are being evaluated for quality, rights and cost. They are not included in a public production offer yet. Early access uses mock generation by default; paid provider execution requires separate setup and a spending limit." },
];

export default function MarketingHome() {
  return <MarketingShell active="product">
    <section className={styles.hero}>
      <div className={styles.heroCopy}>
        <div className={styles.eyebrow}><span className={styles.statusDot} /> THE CREATOR’S AI TEAM</div>
        <h1>Your point of view.<br />A whole team<br /><em>behind it.</em></h1>
        <p>Create an AI influencer with a purpose. Give your team a direction, review the stories that matter, and make something worth sharing.</p>
        <div className={styles.heroActions}><a className={styles.primaryButton} href="mailto:info@techizta.com?subject=Media%20OS%20early%20access">Ask about early access <Arrow /></a><a className={styles.textLink} href="#how-it-works">Explore the platform <span aria-hidden="true">↘</span></a></div>
        <span className={styles.heroFootnote}>Invitation-only pilot. Human approval stays in the loop.</span>
      </div>
      <ContentIllustration />
    </section>

    <section className={styles.beliefStrip} aria-label="Platform principles"><span>A CREATIVE TEAM, WITH STANDARDS.</span><p><Check /> Evidence before claims</p><p><Check /> Your voice, kept consistent</p><p><Check /> You make the final call</p></section>

    <section className={styles.section} id="how-it-works">
      <div className={styles.sectionHeading}><div><span className={styles.eyebrow}>FROM A DIRECTION TO A DRAFT</span><h2>Less blank-page work.<br /><em>More editorial control.</em></h2></div><p>Start with who you want to reach. Your team handles the next steps and brings you clear recommendations, evidence and decisions.</p></div>
      <div className={styles.processGrid}>
        <article className={styles.processCard}><div className={`${styles.processArt} ${styles.identityArt}`} aria-hidden="true"><div className={styles.identityMonogram}>A<span>AI</span></div><div className={styles.identityLines}><b>A voice of your own</b><span>CURIOUS · USEFUL · DISTINCTIVE</span><i /><i /></div><span className={styles.floatingTag}>Your mission, your way</span></div><span className={styles.stepNumber}>01 / DEFINE</span><h3>Give your influencer a purpose.</h3><p>Choose a category, audience and point of view. Keep distinct voices and editorial missions for every influencer you create.</p></article>
        <article className={styles.processCard}><div className={`${styles.processArt} ${styles.researchArt}`} aria-hidden="true"><div className={styles.researchRow}><span>01</span><b>Source</b><i>Captured</i></div><div className={styles.researchRow}><span>02</span><b>Evidence</b><i>Checked</i></div><div className={styles.researchRow}><span>03</span><b>Story angle</b><i>For review</i></div><span className={styles.artLabel}>ILLUSTRATIVE WORKFLOW</span></div><span className={styles.stepNumber}>02 / DISCOVER</span><h3>Let the team find the substance.</h3><p>Research supported official sources or supply your own. Review why a story matters, where its facts came from and what needs attention.</p></article>
        <article className={styles.processCard}><div className={`${styles.processArt} ${styles.approvalArt}`} aria-hidden="true"><div className={styles.miniCarousel}><span>THE NEXT<br /><em>good story.</em></span><i /><small>DRAFT · FOR YOUR REVIEW</small></div><span className={styles.approvalChip}><Check /> Your approval required</span></div><span className={styles.stepNumber}>03 / REFINE</span><h3>Make the final cut.</h3><p>Review sourced drafts and supported carousel renders in one workspace. Approvals stay attached to the exact content you reviewed.</p></article>
      </div>
      <p className={styles.sectionNote}>Pilot coverage: official Spanish business opportunities through BDNS and BOE. Other categories can be configured; automated research needs reviewed source coverage.</p>
    </section>

    <section className={styles.teamSection} id="your-team">
      <div className={styles.teamIntro}><div><span className={styles.eyebrow}>EIGHT ROLES. ONE SHARED DIRECTION.</span><h2>A team with a job to do.<br /><em>And a standard to meet.</em></h2></div><p>Every role has a defined skill, responsibility and validator. Follow real progress, review measured outcomes and see what needs your attention.</p></div>
      <div className={styles.teamGrid}>{roles.map(role => <article className={styles.roleCard} key={role.number}><span className={styles.roleNumber}>{role.number}<Spark /></span><h3>{role.title}</h3><strong>{role.purpose}</strong><p>{role.detail}</p><span className={styles.roleTag}>{role.tag}</span></article>)}</div>
      <div className={styles.teamGuardrail}><span><Check /> The supervisor coordinates. It cannot overrule a block.</span><a href="/ai-disclosure">How we use AI <Arrow /></a></div>
    </section>

    <section className={`${styles.section} ${styles.formatSection}`}>
      <div className={styles.formatVisual} aria-hidden="true"><div className={styles.squareFormat}><span>1:1</span><strong>Make room<br />for a fresh<br /><em>perspective.</em></strong><small>SQUARE</small></div><div className={styles.portraitFormat}><span>4:5</span><strong>A story<br />worth<br /><em>saving.</em></strong><div className={styles.formatFlower}><Spark /></div><small>PORTRAIT</small></div><div className={styles.verticalFormat}><span>9:16</span><strong>Think<br /><em>vertical.</em></strong><small>VERTICAL</small></div><span className={styles.formatCaption}>ILLUSTRATIVE FORMAT PRESETS</span></div>
      <div className={styles.formatCopy}><span className={styles.eyebrow}>BUILT FOR THE FEED</span><h2>The right story.<br /><em>The right canvas.</em></h2><p>A carousel and a vertical video need different treatment. Destination profiles define format guidance, while supported delivery paths check actual media before dispatch.</p><ul><li><Check /> Platform-specific dimensions and safe layout guidance</li><li><Check /> Checks for supported media, captions and disclosure</li><li><Check /> Separate review for content, visuals and the final post</li></ul><div className={styles.availabilityNote}><strong>Where we are today</strong><p>Carousel creation and review are available in the pilot. Live Instagram activation is pending; other publishers and production video are on the roadmap. No tool can promise a viral result.</p></div></div>
    </section>

    <section className={styles.controlSection}><span className={styles.eyebrow}>CREATIVE FREEDOM. CLEAR BOUNDARIES.</span><h2>Your team does the work.<br /><em>You keep the judgment.</em></h2><div className={styles.controlGrid}><div><span>01</span><h3>Know where a claim came from.</h3><p>Factual claims need evidence. Missing, conflicting or expired sources stop the draft from moving forward.</p></div><div><span>02</span><h3>Know what you approved.</h3><p>Changing a draft means fresh checks and fresh approval. Yesterday’s approval cannot authorize tomorrow’s edit.</p></div><div><span>03</span><h3>Know what is enabled.</h3><p>See connection status, provider dependencies and spending controls. An unavailable integration stays unavailable.</p></div></div><a className={styles.textLink} href="/security">Read about our safeguards <Arrow /></a></section>

    <section className={`${styles.section} ${styles.faqSection}`}><div><span className={styles.eyebrow}>A FEW GOOD QUESTIONS</span><h2>Before you<br /><em>meet the team.</em></h2><p>Have something else in mind?</p><a className={styles.textLink} href="mailto:info@techizta.com">Talk to us <Arrow diagonal /></a></div><div className={styles.faqList}>{questions.map(item => <details key={item.question}><summary>{item.question}<span aria-hidden="true">+</span></summary><p>{item.answer}</p></details>)}</div></section>

    <section className={styles.finalCta}><div><span className={styles.eyebrow}>YOUR NEXT CHAPTER</span><h2>Bring the point of view.<br /><em>We’ll bring the workspace.</em></h2></div><div><a className={styles.primaryButton} href="mailto:info@techizta.com?subject=Media%20OS%20early%20access">Ask about early access <Arrow /></a><p>Already invited? <a href="/login">Sign in</a></p></div></section>
  </MarketingShell>;
}
