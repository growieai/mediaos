# Progressive creator journey

The customer path is **Create influencer → Create content → Review and post → Check results**.
The progressive UI does not authorize provider execution or publishing. Identity and portrait checkpoints use migrations 0036 and 0037; see CHARACTER_REFERENCES.md.

## Customer actions

1. On Home choose **Create new**. Choose category, country and language; review suggested
   details. Name, audience, mission and alternate appearance directions are optional edits.
   The review keeps country/language changes under Customize and the create action visible
   in its action bar; selecting a country remains required before a suggestion or creation.
2. Saved setup follows **Appearance → Voice → First story**. It resumes from validated saved
   configuration. A character brief is labelled as a brief, never as a generated face.
3. Choose one influencer on Home. Its current saved story is the primary continuation;
   otherwise choose a recommended voice or a new story topic. The story team retains
   supported-source coverage and evidence rules. Manual research is an optional path.
4. Open the story. **Review story → Final carousel/video → Post → Results** shows the next
   useful action. Technical tabs and history remain available in optional details.
5. Review exact media. Current approved carousel readiness unlocks posting; a confirmed
   saved publication unlocks results. Switching format or changing revisions resets this
   advisory readiness. The server independently revalidates every approval and dispatch.

## Scope and correctness

Home reads setup only for the selected tenant-owned influencer. Its response must match
the current character/visual versions, target and language. Home and setup reads have a
30-second deadline and a retry action; a late response cannot revive an expired attempt.
Selection, principal, tenant, configuration and refreshed workspace changes cancel old reads
and invalidate captured actions. No navigation action creates content, approves, spends or posts.

The selected influencer remains attached to social-account setup and analytics. Results filter
exact influencer IDs and display only confirmed posts and saved platform observations. Missing
counters remain unknown. Content approval is not media approval or permission to post.

The media panel stays mounted after opening while moving between final content and posting.
This retains current read-only status; it does not automatically execute provider calls.
Readiness callbacks include exact workflow, content, research, QA and media/render identifiers.
Stale, blocked, missing, rejected or historical dependencies cannot unlock the next stage.
Leaving the story or changing scope/format clears callbacks and advisory progress.

## Actual deployment limits

- Reviewed portrait import is available. Gemini first-portrait creation is implemented behind
  provider, price and spending gates; it is not enabled merely by creating a profile. A complete
  angle library remains unavailable. A missing portrait keeps images and video blocked.
- Automatic topics require reviewed category/country/source coverage; arbitrary niches do not
  receive fabricated topics. Mock writing is labelled; no model call is implied by a suggestion.
- Hosted live media and paid generation remain disabled. Current providers, reviewed rates,
  spending authorization and exact script/media approval are required for real generation.
- Supported posting is Instagram professional-account carousels when Meta/vault/feature flags
  are activated. Video currently ends in an approved download. Other networks are unavailable.
- Observations require a separately authorized platform fetch. Dashboard refresh reads saved data.
- Additional-influencer and media allowances remain server-enforced; Paddle activation is separate.
- Brand partnerships are a customer goal. Sponsor discovery, deal negotiation and creator earnings
  are not implemented, and the UI does not promise endorsements, reach or revenue.

## Verification

Behavior tests cover single next actions, creation without required customization, correct setup
resume, selected-influencer continuity, invalid setup, stale reads/actions, role/principal/tenant
changes, exact media readiness, blocked approval, publishing prerequisites and real result filters.
Normal verification uses recorded fixtures and makes no paid call or social post. A local browser
walkthrough may use an isolated UI fixture API; that is visual/interaction evidence, not a live
provider, production identity or publication demonstration.
