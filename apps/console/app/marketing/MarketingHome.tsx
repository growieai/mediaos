import Image from "next/image";
import MarketingShell, { Arrow } from "./MarketingShell";
import styles from "./marketing.module.css";
import sofiaConcept from "./sofia-concept.png";

function Spark() {
  return <svg width="25" height="25" viewBox="0 0 32 32" fill="none" aria-hidden="true"><path d="m16 2 3.5 10.5L30 16l-10.5 3.5L16 30l-3.5-10.5L2 16l10.5-3.5L16 2Z" stroke="currentColor" strokeWidth="1.3" /></svg>;
}

function Check() {
  return <svg width="16" height="16" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="m4 10 4 4 8-8" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" /></svg>;
}

function ContentIllustration() {
  return <figure className={styles.heroIllustration} aria-label="Concept storyboard of an AI influencer video, captions and cutaways">
    <div className={styles.illustrationTop}><span><i /> YOUR BRAND, BROUGHT TO LIFE</span><span>VERTICAL VIDEO / CONCEPT</span></div>
    <div className={styles.orbit} aria-hidden="true" />
    <div className={styles.briefNote}><span className={styles.noteIcon}><Spark /></span><div><small>THE BIG IDEA</small><strong>A recognizable face.<br />An unmistakable voice.</strong></div></div>
    <div className={styles.videoStoryboard}><span>THE STORY, IN THREE BEATS</span><div><small>01 / THE HOOK</small><strong>Make them<br /><em>look twice.</em></strong></div><div><small>02 / THE CUTAWAY</small><i aria-hidden="true" /><strong>Show the detail.</strong></div><div><small>03 / THE INVITATION</small><strong>Start a conversation.</strong><Arrow diagonal /></div></div>
    <div className={styles.videoConcept}><div className={styles.videoConceptTop}><span>AI CHARACTER CONCEPT</span><span>9:16</span></div><div className={styles.conceptPortrait}><Image src={sofiaConcept} alt="Static AI-generated concept portrait of Sofía, a fictional influencer" fill sizes="(max-width: 620px) 183px, 233px" priority unoptimized /></div><div className={styles.videoCaption}><span>Meet your next</span><strong>brand voice.</strong></div><div className={styles.videoConceptBottom}><span>CAPTIONS + CUTAWAYS</span><span>STORYBOARD</span></div></div>
    <div className={styles.reviewNote}><span className={styles.checkCircle}><Check /></span><div><strong>You direct. Your team creates.</strong><small>Your approval is part of the story.</small></div></div>
    <figcaption>Static AI character concept · not a generated video or published post</figcaption>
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
  { question: "What does it mean to create an AI influencer?", answer: "You shape a digital creator around your brand: their identity, voice, audience and editorial mission. An agent team supports their content workflow. Your influencer is a fictional AI character with its own clearly disclosed identity. Early access is by invitation; video and live social publishing are not enabled yet." },
  { question: "Can I use Media OS for my clients?", answer: "You can discuss a client brand’s content needs during early access and configure distinct influencer identities and missions. You need authority to use its brand, content and accounts. Dedicated agency client administration, client billing and approval portals are not included in the current pilot." },
  { question: "Is Media OS fully autonomous?", answer: "It is an agent-led workspace with deliberate checkpoints. Agents can research supported sources, recommend stories and prepare drafts. You retain control over approvals and publishing. Continuous scheduling and wider source coverage are still being developed." },
  { question: "Can I create more than one influencer?", answer: "The workspace supports multiple influencers, with their own missions, voices, audiences and content categories. Final customer pricing and allowances are being evaluated before paid enrollment opens." },
  { question: "Can it research any topic or country?", answer: "You can define different categories and editorial directions. Automated official-source research currently covers configured Spanish business opportunities through BDNS and BOE. When reliable source coverage is missing, the team asks for a source or a decision instead of inventing research." },
  { question: "Can I connect my social accounts and publish now?", answer: "The Instagram carousel integration is prepared behind account, provider and approval checks. Live activation is pending. Publishing to other networks and video publishing are still on the roadmap. A format preview does not mean a platform connection is available." },
  { question: "What about AI video and talking influencers?", answer: "Voice and video creation is being evaluated for quality and rights. It is not included in a public production offer yet. Early access uses preview generation by default; live creation must be enabled for your workspace, with its allowance shown before you start." },
];

export default function MarketingHome() {
  return <MarketingShell active="product">
    <section className={styles.hero}>
      <div className={styles.heroCopy}>
        <div className={styles.eyebrow}><span className={styles.statusDot} /> A NEW FACE FOR YOUR BRAND</div>
        <h1>Create your<br /><em>AI influencer.</em></h1>
        <p>Build a digital presence for your business or your clients. Give your influencer a voice, a point of view and a team working toward your next video, carousel and social post.</p>
        <div className={styles.heroActions}><a className={styles.primaryButton} href="mailto:info@techizta.com?subject=Media%20OS%20early%20access">Ask about early access <Arrow /></a><a className={styles.textLink} href="#how-it-works">See the vision <span aria-hidden="true">↘</span></a></div>
        <div className={styles.heroAvailability}><strong>Invitation-only pilot</strong><span>Create and review carousels today. Live video and social publishing are not enabled yet.</span></div>
      </div>
      <ContentIllustration />
    </section>

    <section className={styles.beliefStrip} aria-label="Platform principles"><span>YOUR PRESENCE. YOUR WAY.</span><p><Check /> A distinctive brand voice</p><p><Check /> Stories with substance</p><p><Check /> You make the final call</p></section>

    <section className={styles.section} id="how-it-works">
      <div className={styles.sectionHeading}><div><span className={styles.eyebrow}>THE VISION: FROM IDENTITY TO IMPACT</span><h2>Make your brand<br /><em>part of the conversation.</em></h2></div><p>For your own brand or a client’s next chapter: an influencer with a consistent identity, a flow of useful content, and a clear path from your approval to your audience.</p></div>
      <ol className={styles.journeyStrip} aria-label="Product journey and availability"><li><span>01 / SHAPE</span><strong>Your influencer</strong><small>In the pilot</small></li><li><span>02 / CREATE</span><strong>Videos & content</strong><small>Carousels today · video ahead</small></li><li><span>03 / REVIEW</span><strong>Your approval</strong><small>In the pilot</small></li><li><span>04 / SHARE</span><strong>Social publishing</strong><small>Live activation pending</small></li><li><span>05 / LEARN</span><strong>What resonates</strong><small>Connected insights pending</small></li></ol>
      <div className={styles.processGrid}>
        <article className={styles.processCard}><div className={`${styles.processArt} ${styles.identityArt}`} aria-hidden="true"><div className={styles.identityMonogram}>A<span>AI</span></div><div className={styles.identityLines}><b>A voice of your own</b><span>CURIOUS · USEFUL · DISTINCTIVE</span><i /><i /></div><span className={styles.floatingTag}>Your mission, your way</span></div><span className={styles.stepNumber}>A CREATOR WITH A PURPOSE</span><h3>Make your brand recognizable.</h3><p>Shape an influencer around your audience and expertise. Give each identity its own voice, categories and mission, so the content has a reason to exist.</p></article>
        <article className={styles.processCard}><div className={`${styles.processArt} ${styles.researchArt}`} aria-hidden="true"><div className={styles.researchRow}><span>01</span><b>Source</b><i>Captured</i></div><div className={styles.researchRow}><span>02</span><b>Evidence</b><i>Checked</i></div><div className={styles.researchRow}><span>03</span><b>Story angle</b><i>For review</i></div><span className={styles.artLabel}>ILLUSTRATIVE WORKFLOW</span></div><span className={styles.stepNumber}>CONTENT WORTH SHOWING UP FOR</span><h3>Turn expertise into good stories.</h3><p>Bring a topic or use supported source discovery. Your team finds an angle, preserves the evidence and prepares a carousel draft for your review.</p></article>
        <article className={styles.processCard}><div className={`${styles.processArt} ${styles.approvalArt}`} aria-hidden="true"><div className={styles.miniCarousel}><span>THE NEXT<br /><em>good story.</em></span><i /><small>DRAFT · FOR YOUR REVIEW</small></div><span className={styles.approvalChip}><Check /> Your approval required</span></div><span className={styles.stepNumber}>YOUR NAME ON THE FINAL CUT</span><h3>Keep the taste. Delegate the steps.</h3><p>Review the exact draft and visuals before approval. The next step is a supported social connection and an authorized post, with live activation still pending.</p></article>
      </div>
      <p className={styles.sectionNote}>Pilot coverage: official Spanish business opportunities through BDNS and BOE. Other categories can be configured; automated research needs reviewed source coverage.</p>
    </section>

    <section className={styles.teamSection} id="your-team">
      <div className={styles.teamIntro}><div><span className={styles.eyebrow}>THE TEAM BEHIND YOUR INFLUENCER</span><h2>You bring the ambition.<br /><em>The team brings the process.</em></h2></div><p>Research, editing, writing, design and review work toward one outcome: content you can stand behind. Every role has a defined job, a validator and visible progress.</p></div>
      <div className={styles.teamGrid}>{roles.map(role => <article className={styles.roleCard} key={role.number}><span className={styles.roleNumber}>{role.number}<Spark /></span><h3>{role.title}</h3><strong>{role.purpose}</strong><p>{role.detail}</p><span className={styles.roleTag}>{role.tag}</span></article>)}</div>
      <div className={styles.teamGuardrail}><span><Check /> The supervisor coordinates. It cannot overrule a block.</span><a href="/ai-disclosure">How we use AI <Arrow /></a></div>
    </section>

    <section className={`${styles.section} ${styles.formatSection}`}>
      <div className={styles.formatVisual} aria-hidden="true"><div className={styles.squareFormat}><span>1:1</span><strong>Make room<br />for a fresh<br /><em>perspective.</em></strong><small>SQUARE</small></div><div className={styles.portraitFormat}><span>4:5</span><strong>A story<br />worth<br /><em>saving.</em></strong><div className={styles.formatFlower}><Spark /></div><small>PORTRAIT</small></div><div className={styles.verticalFormat}><span>9:16</span><strong>Think<br /><em>vertical.</em></strong><small>VERTICAL</small></div><span className={styles.formatCaption}>ILLUSTRATIVE FORMAT PRESETS</span></div>
      <div className={styles.formatCopy}><span className={styles.eyebrow}>VIDEOS. CAROUSELS. A CONSISTENT PRESENCE.</span><h2>Show up in the format<br /><em>your story deserves.</em></h2><p>The ambition is a creator who can speak to camera, bring a story to life with cutaways, and turn useful ideas into carousels. Each format needs its own creative treatment and checks.</p><ul><li><Check /> A consistent voice across your content</li><li><Check /> Destination-specific dimensions, captions and disclosure</li><li><Check /> Your review before the final post</li></ul><div className={styles.availabilityNote}><strong>Where we are today</strong><p>Carousel creation and review are available in the pilot. Live Instagram activation is pending; other publishers and production video are on the roadmap. No tool can promise a viral result.</p></div></div>
    </section>

    <section className={styles.controlSection}><span className={styles.eyebrow}>CREATIVE FREEDOM. CLEAR BOUNDARIES.</span><h2>Your team does the work.<br /><em>You keep the judgment.</em></h2><div className={styles.controlGrid}><div><span>01</span><h3>Know where a claim came from.</h3><p>Factual claims need evidence. Missing, conflicting or expired sources stop the draft from moving forward.</p></div><div><span>02</span><h3>Know what you approved.</h3><p>Changing a draft means fresh checks and fresh approval. Yesterday’s approval cannot authorize tomorrow’s edit.</p></div><div><span>03</span><h3>Know what is enabled.</h3><p>See your plan allowance, connected accounts and available creation tools. An unavailable feature stays unavailable.</p></div></div><a className={styles.textLink} href="/security">Read about our safeguards <Arrow /></a></section>

    <section className={`${styles.section} ${styles.faqSection}`}><div><span className={styles.eyebrow}>A FEW GOOD QUESTIONS</span><h2>Before you<br /><em>meet the team.</em></h2><p>Have something else in mind?</p><a className={styles.textLink} href="mailto:info@techizta.com">Talk to us <Arrow diagonal /></a></div><div className={styles.faqList}>{questions.map(item => <details key={item.question}><summary>{item.question}<span aria-hidden="true">+</span></summary><p>{item.answer}</p></details>)}</div></section>

    <section className={styles.finalCta}><div><span className={styles.eyebrow}>YOUR BRAND’S NEXT CHAPTER</span><h2>Who could be the face<br /><em>of your next big idea?</em></h2></div><div><a className={styles.primaryButton} href="mailto:info@techizta.com?subject=Media%20OS%20early%20access">Ask about early access <Arrow /></a><p>Already invited? <a href="/login">Sign in</a></p></div></section>
  </MarketingShell>;
}
