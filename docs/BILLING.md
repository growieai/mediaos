# Billing boundary

This module is a gated Paddle Billing and entitlement foundation. No account, payment,
subscription or paid provider is enabled by installing it. Live Paddle checkout has not
been verified without merchant credentials, an approved checkout domain and webhook setup.

Confirmed commercial terms are the first influencer free, then USD 49 per additional
influencer per month, including ten videos and ten carousels. The smaller free allowance
and video-duration ceilings remain the proposed initial policy, implemented for testing;
review them with actual provider costs before advertising or enabling live checkout.

The default versioned plan is one free influencer per verified billing account, three
carousels each UTC calendar month, and one lifetime video trial capped at 15 seconds.
Each additional subscribed influencer is USD 49/month before applicable checkout taxes,
with ten carousels and ten videos of up to 30 seconds per Paddle billing period. A carousel
counts once, not per slide. Successful generation consumes one unit; replaying the same
workflow or media run does not consume another. Text revisions reuse the workflow unit.
An intentional new generation uses a new operation and another unit.

## Database authority

Private tables are inaccessible to the runtime role. Billing is scoped to a verified
customer account, with explicit tenant mappings; tenant ADMIN is not billing ownership
and cannot grant exemptions or alter provider prices/budgets. Public summary functions
derive the tenant from authenticated context and never expose other workspaces' content.
An account lock serializes free slots, paid seats and the last remaining content unit.
Relational ownership and unique operation keys enforce lineage and idempotency.

The maintenance-only owner exemption uses stable principal/account IDs and an audit
reason, never email matching. It does not waive evidence, QA, approvals, tenant boundaries,
provider spending policies or publication decisions. Existing unenrolled internal tenants
are explicitly reported `UNENROLLED` for rollout compatibility; they are not customer plans.
Any future public/customer onboarding must enroll the verified billing account first.

The account's sandbox/live environment is immutable. Customer and subscription bindings
must match it. Sandbox accounts can exercise mock workflows and signed webhook fixtures;
database guards reject every real provider skill, text-AI reservation and paid media job.
A sandbox subscription cannot enable live generation by changing application settings.

Database triggers reserve carousel units before research, enforce paid subscription state
on resumed stages, settle only delivered passing drafts and release definite failures.
Unknown paid outcomes hold their unit until maintenance reconciliation. Media reserves
before speech, applies a conservative narration-length preflight, validates actual audio
before avatar submission and final measured video before settlement. Provider cost logs and
operating budgets remain separate from customer content units. Retries retain the same
unit and existing bounded provider attempts; they never reset provider spending records.
An initially blocked carousel can be edited through the existing revision API: its released
unit is atomically re-reserved against the current allowance and audited before fresh QA.
Unknown outcomes cannot use that repair path. Once a passing draft has already consumed its
unit, later text revisions and their QA do not consume another unit.

## Customer price and private cost boundary (0038)

The approved customer subscription remains USD 49 per additional influencer per month.
Customer product APIs and screens expose plan allowances, status and customer prices,
not provider rates, reservations, budgets, model usage receipts or actual generation costs.
Financial facts in research and content, such as a grant amount, remain intact.
These are response projections; full operational records remain persisted for reconciliation.

Internal policy and economics APIs require `billing_platform_operator()`: the current
tenant must map to an explicitly exempt account, the authenticated principal must be
that account's stable owner, and that principal must have tenant ADMIN permission.
An ordinary customer ADMIN or another administrator in the owner's workspace cannot
access these controls. No email string confers this permission.

Generation consent pins an offer/policy identifier. The server derives internal limits;
the browser cannot choose a cheaper reservation, and identical request keys preserve
the original pinned reservation. Character generation is currently included only for
the maintenance-enrolled owner workspace. Customer portrait retail pricing/allowance
is not configured, so customer generation fails closed at both API and database boundaries.
This does not disable authorized portrait import or alter the subscribed video/carousel units.

The internal economics planner targets 70% contribution margin by default, including
modeled fees, losses and operations as well as generation. This is stricter than the
requested 70% provider-only gross-margin floor. It calculates proposed retail minimums
only for complete current assumptions; it neither changes the USD 49 catalog nor charges
a customer. Real provider invoices, quality acceptance and merchant setup remain required
before declaring the paid package profitable or enabling live checkout.

## Paddle lifecycle

Checkout requires the explicit feature flag, matching environment API key, public client
token, webhook secret, a recently verified server-configured catalog price, an explicitly
bound provider customer and the authenticated billing owner. The server requests exactly
one USD 49 monthly item. It validates the returned subtotal, tax, total, customer, item and
approved-domain checkout URL. The console must open the returned transaction through
Paddle.js; browser success cannot grant an entitlement.

A durable checkout attempt is committed before the provider POST. Concurrent/replayed keys
reuse it. After a browser reload, a new key in the same authorized workspace returns the
account's outstanding exact checkout with no new provider POST. `READY` can reopen Paddle;
`PENDING` and `UNKNOWN_OUTCOME` remain held and cannot start another charge attempt.
No write is automatically retried; uncertain results stay `UNKNOWN_OUTCOME`, and
a crash after dispatch leaves `PENDING` for reconciliation. Signed exact-plan activation
completes the matching ready checkout. Uncertain/abandoned checkouts currently require
operator reconciliation before another purchase; do not blindly release their lock.

Webhook HMAC-SHA256 verifies `ts:rawBody`, with a five-second past/future window and support
for multiple rotation signatures. The database repeats signature verification against its
maintenance-provisioned secret. Events are deduplicated by event ID, ordered by occurred_at,
and bound by the known provider customer, never tenant/account IDs from custom_data.
Identical signed event data delivered under a new notification ID remains an idempotent
replay; changing the event type, occurrence time or data under an existing event ID fails.
Older events cannot overwrite newer state; simultaneous conflicting snapshots fail closed.
Past-due, paused, expired and canceled subscriptions cannot reserve additional work.
There is no automatic grace period. A scheduled cancellation retains the active subscription
until Paddle reports its effective canceled state or the paid period expires. Pausing, failed
payment and quantity reductions stop affected new provider stages, including resumed work.
Cancellation is terminal; a canceled subscription cannot be resurrected by another event.
Approved refund/chargeback events retain a payment-review hold until documented maintenance
resolution, even if later ordinary subscription updates arrive.
Partial approved refunds conservatively request review as well; the foundation does not
automatically calculate prorated credits or make refund requests.

## Internal API

- `GET /v1/billing/summary`: authenticated tenant summary; returns `UNENROLLED`, `ENROLLED`
  or `OWNER_EXEMPT`, the plan, exact per-influencer usage/limits and provider readiness.
  Counts include reserved, delivered and uncertain units; definitively released units are
  excluded. The public Paddle client token appears only when this caller can checkout.
- `POST /v1/billing/checkout`: authenticated account owner plus tenant ADMIN; input is only
  an idempotency key. Responses are `PENDING`, `READY`, `COMPLETED`, `FAILED` or
  `UNKNOWN_OUTCOME`. Neither a price, quantity, tenant binding nor exemption is client writable.
- `POST /v1/billing/paddle/webhook`: provider-authenticated raw-body endpoint, with strict
  size limits and HMAC proof repeated by the database. It is disabled with the billing flag.

Browser cookie mutations retain exact-origin CSRF checks. The provider webhook is the
deliberate exception to browser-session authentication, not an exception to signature proof.
Runtime functions expose tenant-scoped projections while all account, customer, event,
subscription, slot, checkout, usage and audit tables remain private and deny runtime access.

## Maintenance commands

Use the separate Media OS migration connection; never point these commands at Growie's DB.
Keep `PADDLE_API_KEY`, `PADDLE_WEBHOOK_SECRET` and database credentials in private environment
configuration. The public `PADDLE_CLIENT_TOKEN` is specifically intended for Paddle.js.

```bash
python -m app.billing.admin enroll --tenant TENANT_UUID --owner-principal PRINCIPAL_UUID --reason "Verified customer account enrollment"
python -m app.billing.admin enroll --tenant TENANT_UUID --owner-principal PRINCIPAL_UUID --owner-exempt --reason "Explicitly authorized internal platform owner"
python -m app.billing.admin configure-provider
python -m app.billing.admin bind-customer --account ACCOUNT_UUID --customer ctm_PROVIDER_ID --environment live
python -m app.billing.admin reconcile-usage --usage USAGE_UUID --outcome RELEASED --reason "Provider lookup proved no output was generated"
python -m app.billing.admin clear-payment-review --account ACCOUNT_UUID --reason "Documented merchant review resolved this dispute"
```

Use `enroll --environment sandbox` for a separate sandbox customer. Do not enroll the
production owner in sandbox merely to run tests. `configure-provider` performs only an
authenticated catalog GET and records the verified contract/secret, never a charge.

## Remaining merchant acceptance

Video planning now reads the server allowance before drafting: the free trial uses
15 seconds and at most 150 narration characters; the paid plan uses 30 seconds and
300 characters. These are conservative pre-dispatch limits, not a promise of measured
speech duration. Facts and AI disclosure remain complete. A draft that cannot fit
requires a revision before speech; existing plan receipts retain their original verdicts.

A confirmed layout or measured-duration failure before any avatar submission is saved
as blocked and releases its video unit through the billing audit. Provider cost reservations
remain recorded. Running or uncertain provider attempts and any avatar submission cannot
use this release path. They require the existing recovery/reconciliation process.

The console can poll and compose an already submitted video through a free-only endpoint
while its view is open. That endpoint cannot generate speech, upload inputs, or submit an
avatar. Its existing reserved video unit can finish after a subscription expires. New paid
work still needs explicit consent, current entitlement and provider budget. Media and script
model budgets remain separate; no aggregate ceiling is advertised.

Validate a real sandbox checkout, renewal, payment failure, cancellation, signed webhook,
refund and crash reconciliation before enabling live billing. Customer portal, self-service
cancellation, abandoned checkout recovery, first-influencer upgrade, proration/refund policy
and public customer verification are not advertised as complete by this foundation.
The approved domain also needs a default payment-link configuration and a matching Paddle.js
client token. Enable only after actual merchant testing; deterministic tests intercept every
provider request and are not a live acceptance claim. The focused suite passed 63 tests;
five targeted checkout-recovery/event-replay tests passed after the final deduplication
fix (64 billing tests now exist). Each PostgreSQL run migrated an empty disposable database.

Official contracts checked September 29, 2026:
- [Signature verification](https://developer.paddle.com/webhooks/about/signature-verification/)
- [Webhook ordering and idempotency](https://developer.paddle.com/webhooks/about/how-webhooks-work/)
- [Catalog price](https://developer.paddle.com/api-reference/prices/get-price/)
- [Create a checkout transaction](https://developer.paddle.com/api-reference/transactions/create-transaction/)
- [Subscription status](https://developer.paddle.com/webhooks/subscriptions/subscription-updated/)
- [Refunds and chargebacks](https://developer.paddle.com/webhooks/adjustments/adjustment-created/)
- [Paddle.js client tokens](https://developer.paddle.com/paddle-js/about/client-side-tokens/)
