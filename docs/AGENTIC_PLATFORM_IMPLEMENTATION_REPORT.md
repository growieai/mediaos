# Agent organization and platform delivery

This release adds a bounded agent organization, story recommendations, destination media rules,
and a disabled-by-default Paddle entitlement foundation. It preserves the existing evidence,
tenant RLS, content/visual approvals, exact-post authorization and provider budget boundaries.
It does not claim fully autonomous publishing or completed external-provider acceptance.

## User journey

- **Create content** opens the story team instead of the detailed source-entry form.
- An influencer can have multiple categories, audience segments, places and content pillars.
- Supported official-source research runs through persisted supervisor, researcher, editor and
  independent validator steps. Recommendations include reasons, provenance and a next action.
- New missions can explicitly inherit a reviewed workspace research policy through an ADMIN
  action. Unsupported categories remain visible as missing source coverage.
- A current, verified proposal becomes a persisted sourced draft using existing workflow/QA
  infrastructure. Human content, visual and publication approvals remain separate.
- **AI team** shows capability contracts, measured research outcomes and missing dependencies.
- **Channels** shows destination size presets, guideline review dates and publishing limitations.
- **Plan & usage** shows server-enforced allowances and opens Paddle only when fully configured.

## Implementation

Migration **0022** adds immutable editorial profiles, persisted research cycles/attempts/proposals,
source coverage, workflow lineage and audit. It reuses the existing discovery, evidence, scoring,
WorkflowRun, SkillRun and CostEvent services. The supervisor cannot self-authorize publication.

Migration **0023** adds maintenance-enrolled billing accounts, tenant links, free/paid/owner slots,
versioned allowances, usage reservations, Paddle customer/subscription/checkout state and immutable
webhook receipts. Account locks guard concurrency. Signed provider events establish paid access;
browser callbacks cannot. Sandbox entitlements cannot fund real generation. Owner exemption uses
stable maintenance-bound IDs and leaves provider budgets and QA intact.

Platform profiles separate hard format constraints from editorial recommendations and current
documentation limitations. Validation inspects actual persisted media bytes. Rules and policy
hashes are rechecked at Instagram plan authorization and every dispatch attempt. Other platform
publishers are explicitly deferred, even if an offline format assessment passes.

## Validation record

Final verification results are recorded after the complete regression, production build and
deployment checks finish. Focused checks already exercise tenant isolation, quota races, webhook
signatures/replay, sandbox isolation, source provenance, stale profiles, invalid approvals,
interruption/retry, platform rules and browser session isolation.

Independent reviews found and corrected sandbox-paid-access isolation, released-quota revision
recovery, proposal/version races, nullable action-request expiry and stale browser responses.
No real Paddle payment, paid model/video call or social post is performed by these tests.

## Remaining external acceptance

- **Meta:** approved app/account, scoped credentials, selected supported API version, callback and
  webhook setup, then controlled real publish/insights acceptance. Instagram carousel is the
  prepared transport; other networks and video publishing still need dedicated adapters.
- **Paddle:** merchant account, approved domain, matching environment/API and client tokens,
  exact USD49 monthly price, bound customer, webhook signing secret, sandbox lifecycle acceptance,
  commercial allowance sign-off, then explicit live enablement. No checkout is enabled by default.
- **AI/media:** provider credentials, account-specific voice/avatar permissions, reviewed prices
  and bounded spending policies. Existing mock mode remains the default. Live quality acceptance
  is separate from adapter tests and budget safeguards.
- **Research:** BDNS/BOE cover configured Spain business opportunities. Other countries/categories
  need reviewed connectors and mission coverage. Camara access remains a separate dependency.
- **Continuous operation:** the bounded worker is manually runnable. Production scheduling,
  monitored job execution and off-host operational recovery still need provisioning.
- Public signup, customer self-service billing enrollment/portal, and automatic cross-platform
  publishing are not represented as delivered by this release.

See [organization](AGENT_ORGANIZATION.md), [platform policies](PLATFORM_MEDIA_POLICIES.md),
[billing](BILLING.md), and [local development](LOCAL_DEVELOPMENT.md) for exact contracts and commands.
