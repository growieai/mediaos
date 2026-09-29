# Public website and commercial launch boundaries

Date: 2026-09-29. This change separates a public product website from the invited,
authenticated pilot. It does not enable customer signup, real generation, payments or publishing.

## Routes and authentication

`/` is the marketing homepage; `/pricing` explains proposed plan structure without a final
price or checkout. `/terms`, `/privacy`, `/acceptable-use`, `/refunds`, `/cookies`, `/security`
and `/ai-disclosure` are public, versioned policies. Contact is `info@techizta.com`; operator is
Techizta Services Private Limited. No registered address or jurisdiction has been invented.

All product views remain inside `/app`, which validates its cookie with the private backend
before rendering any workspace. A cookie's presence is insufficient. Invalid, expired or
revoked sessions redirect to `/login`; an unavailable identity service fails closed with a
retry screen. Identity schema, expiry and roles are validated. The page has no shared cache
and is excluded from indexing. Business APIs independently retain tenant/role authorization.
Public provider callback routes retain their existing signature/capability and feature gates.

The dedicated `/login` page uses existing email/password and one-time setup endpoints. New
invitation/reset URLs use `/login#setup=…`; the old root fragment URL still works through a
bridge. Setup secrets stay in the fragment, are removed immediately and are not forwarded
as query parameters. Sign-out revokes the server session; a failed sign-out hides workspace
data and offers retry. Focus/per-minute revalidation and API 401 signals clear expired access.
Only administrator-invited accounts exist; no new public signup or terms-acceptance ledger is
claimed. See [user login](USER_LOGIN.md) and [security](SECURITY.md).

## Public design and privacy

The responsive site uses local CSS/SVG illustrations, native fonts, accessible headings,
landmarks, mobile navigation, policy contents links and FAQs. It has no external analytics,
advertising pixels, media-provider requests, checkout script or signup form. Illustrations
are explicitly labeled and no invented customer, performance or virality claims appear.
Metadata, an OG image, favicon, sitemap and robots rules cover public routes. No private
workspace information is pre-rendered into marketing pages.

Policy copy describes the current pilot, source evidence, human approval, rights in inputs,
synthetic identity disclosure, processor dependencies, session cookies and administrator-led
retention/recovery. It is an initial policy draft, not a legal opinion or verified worldwide
compliance. Current hosting behavior and disabled integrations must be rechecked whenever
deployment changes; changing software flags without reviewing these disclosures is unsafe.

## Pricing and model decisions

The authenticated unenrolled/owner billing view labels allowances as a pilot proposal.
Existing enrolled billing terms and server validation are unchanged; no migration or new
price is introduced. Public paid checkout stays disabled. The research in
[unit economics and model strategy](UNIT_ECONOMICS_AND_MODEL_STRATEGY.md) models full usage,
paid failures, support and free-user burden. Assumptions are separate from measured costs.
Wan2.2 I2V cutaways and audio-driven S2V are distinct products. No model was downloaded,
GPU rented, provider called or paid quality test performed for this change.

## Commercial launch dependencies

- Final allowance, video length/quality, measured accepted-output cost and pricing decision.
- Confirmed business/merchant details, counsel review for operating markets, applicable
  controller/processor agreements and international-transfer/retention arrangements.
- A verified support inbox and practical support/privacy request handling. Publishing the
  requested email does not prove inbox delivery.
- Paddle account/domain approval, final cancellation/refund/renewal terms and real checkout,
  webhook, reconciliation and cancellation acceptance. The current pricing page is not a
  completed commercial offer and does not satisfy payment onboarding by itself.
- Licensed provider credentials, approved spend limits and real voice/video quality acceptance.
  The selected voice ID alone does not establish current commercial rights or its rate.
- Platform accounts, app review/permissions and separately authorized live publishing/insights
  tests; unsupported destinations remain deferred.
- Encrypted off-site backup, monitored alerts, recovery objectives and host-loss rehearsal.
  Existing same-host backups do not protect against loss of the host.
- Current release publication approval and passing hosted CI. A private server build is not
  a hosted GitHub CI run.

The public site and authenticated pilot can be tested independently of those commercial
dependencies. Do not label the entire product commercially production-ready while they remain.
