# Appearance activation verification

The Appearance tab previously offered portrait import but hid Generate entirely when
hosted generation was unavailable. Hosted configuration fixed the character flag off,
had no Gemini key and had no tenant generation price or spending policy.

## Implemented changes

- `CharacterStudio.tsx` shows Generate with actionable disabled reasons for missing
  activation, connection, budget, permission or unresolved work. The captured handler
  still rejects unavailable generation. Generate/import precede optional controls.
- `InfluencerSetup.tsx` keeps saved direction collapsed and moves optional identity
  editing after the primary appearance actions. Revision and approval pins are retained.
- Standalone Compose permits explicit default-off manual character activation. Deployment
  preflight allows only a bounded optional Gemini credential in the private runtime file;
  other provider/admin credentials remain forbidden there.
- Key validation supports bounded legacy and authorization-key forms. This is syntax
  validation, not authentication or quota proof. See Google's
  [authorization-key documentation](https://ai.google.dev/gemini-api/docs/api-key).
- Six new frontend cases cover availability reasons and action ordering; deployment tests
  cover strict flags, key placement/form, secret-safe failures and no generation on startup.

Source commits are `521d8c1` and `7a2e30a`. The deployed source is
`7a2e30a0ceb9ab5e5b54beb69faf4d8644891cc8`. No public Git push was performed for this change.

## Hosted configuration and safeguards

Activation completed at **2026-10-01 19:03:10 UTC** on `mediaos.growie.ai`.
Only Media OS API and console were replaced. Existing Media OS PostgreSQL and ingress,
and the three existing Growie containers, retained their identities, images and start
timestamps. Schema remains **0037**; all migration sources were verified byte-identical.
No migration was run or required.

The existing owner workspace received versioned policies through the guarded administrator
functions, in one authenticated maintenance transaction. The maximum retained reservation
is **USD 4.20 per attempt and USD 4.20 per UTC day**, expiring at
**2026-10-08 19:02:35 UTC**. This permits one maximum-sized paid attempt per day for this
pilot. It is a conservative reservation, not an observed bill or image-price promise.
Other tenants received no enabled policy. The API holds the existing Gemini credential
in a private runtime environment; the console, ingress and maintenance services do not.

Speech/video, story-image generation, social connections/dispatch, automatic publishing
and replies remain disabled. Text remains in mock mode. Startup and refresh create no
portrait jobs. Every generation still needs a manual operator action with the displayed
maximum, current identity, current price policy and an unexpired spending policy.
Ambiguous paid attempts retain their reservation and are not automatically resubmitted.
Human portrait review and exact-revision visual-reference approval remain mandatory.

A quiesced database/private-asset backup was retained under
`/srv/mediaos/backups/before-7a2e30a`. The protected activation receipt is
`/srv/mediaos/artifacts/release-7a2e30a.json`. Secrets are absent from committed sources,
build archives, browser responses and this report.

## Verification actually performed

| Check | Result |
| --- | --- |
| Full frontend tests | 820 passed |
| Offline deployment module | 220 passed; one POSIX ownership check skipped on Windows |
| TypeScript check and production frontend build | Passed |
| Changed Python files: Ruff lint and formatting | Passed |
| Independent UI/configuration and activation review | No material findings |
| Production portrait adapter's official model metadata GET | Passed; typed input/output capacity 65,536 tokens |
| Authenticated saved setup and character collection contracts | All seven saved influencers passed |
| Public HTTPS/auth boundary | Home/login 200; unauthenticated app redirects to login; proxy rejects with 401 |
| Real user browser, Arjun Appearance | Generate visible and enabled with USD 4.20 maximum |
| Observed character runs/jobs at activation verification | Zero / zero |
| Agent paid generation, identity mutation, approval or social posting | None |

The earlier complete backend suite result is recorded in
`IDENTITY_CHARACTER_IMPLEMENTATION_REPORT.md`; this UI/configuration-only follow-up ran
the affected deployment module rather than repeating that entire database suite.

## User test and remaining limits

Open the saved influencer's Appearance tab and choose **Generate portrait** only when
ready to incur the displayed reservation. Inspect the resulting image and complete its
review before saving the reference and continuing to voice. An authorized portrait can
still be imported without a paid generation policy.

The repair demonstrates live connection/readiness and the enabled user action. No paid
portrait was generated by the agent, so account generation quota, actual charge and image
quality are not yet demonstrated. This remains a first portrait, not a reviewed multi-angle
character pack. Finished videos, automatic topic discovery for unsupported countries and
social publication are not established by this deployment. The temporary spending policy
must be explicitly renewed or revised for testing after its expiry.
