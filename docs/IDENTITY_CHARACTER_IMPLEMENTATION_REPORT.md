# Identity and reviewed appearance implementation

India targeting previously reused an English Alex suggestion, and voice ranking did not
enforce the character's presentation. Profile creation also stopped at a text appearance
brief. This change adds consistent editable suggestions, guarded corrections for existing
influencers and a real reviewed first-portrait checkpoint.

## Behavior

- India suggestions use Arjun, Ananya and Kiran with separately declared fictional
  presentation. Changing country or presentation refreshes untouched suggestions while
  preserving user edits. Neither names nor targeting infer a person's gender or ethnicity.
- Presentation is persisted in character configuration and enforced by curated voice
  filtering and the protected database selection function. Missing metadata cannot satisfy
  an explicit masculine/feminine constraint.
- Existing identities can be corrected against exact current revisions. Presentation or
  direction changes require a new reference; actual edits require a fresh voice binding.
  Original creation receipts, historical content and approvals remain immutable.
- Appearance precedes voice and the first story. Import or explicitly generate a first
  portrait, review its exact private bytes, then save the current reference and continue.
  A portrait is not represented as a complete angle library.
- Paid execution uses a persisted single attempt, explicit maximum reservation and current
  platform price/spending gates. Unknown outcomes retain their reservation and block blind
  replacement. Free recovery cannot submit a new paid request. Actual costs remain unknown
  when the provider has not supplied authoritative charge evidence.

## Persistence and security

Migration 0036 adds explicit presentation, guarded identity revisions and protected voice
compatibility. Migration 0037 adds five character tables with forced tenant RLS and runtime
SELECT-only grants. Guarded functions enforce current ownership, revisions and exact human
approval. Private normalized PNGs are immutable, content-addressed and checked before use.
Ingress, console and API permit the larger upload body only on the exact UUID-shaped
character-create POST route; other body limits remain unchanged. Ingress direct API
restrictions and application authentication still apply. No provider credential reaches
the browser.

Character job telemetry joins operational cost reporting. Story evidence, QA, content approval,
script approval, final-media approval and social dispatch retain their existing boundaries.
See [character references](CHARACTER_REFERENCES.md) for detailed contracts and recovery.

## Verification

The full backend suite passes 2,997 tests with three skips. It recreates the disposable
PostgreSQL database from empty schemas, migrates to 0037 and verifies the restricted
runtime role and tenant boundaries. The console suite passes all 814 tests, its type
check and production build. Backend Ruff lint/format checks and mypy pass (170 source
files). An additional offline deployment module passes 140 tests with one
platform-specific skip, including 47 upload boundary cases added after full-suite
collection. These module counts overlap with the full suite. The
exact pinned production Caddy image validates the candidate configuration. Ten isolated
HTTP checks verify actual accepted portrait sizes and rejected unrelated/oversized
bodies without public ports or production application/TLS state.
Independent review findings were fixed and regression tested. Production deployment
status is recorded separately after activation; test success alone does not certify it.
Normal tests use isolated tenants, synthetic raster bytes and recorded provider responses;
they do not spend provider credit or publish a post. A separate browser walkthrough uses
an explicitly isolated local fixture API, demonstrating suggestions and navigation rather
than live media quality or a production character.

## Remaining dependencies

Production provider activation is separate: current credentials, reviewed price policy,
spending limits and human review are required. Automatic India topic research requires
reviewed India sources/audiences; selecting India cannot borrow Spain source coverage.
Meta permissions, a connected professional account and publishing activation are still
required for Instagram carousels. Video currently ends in reviewed download. Other social
networks, a complete reviewed angle library and sponsor earnings are deferred.

This report does not certify a real paid portrait, final video quality, automatic India
research or a live social post.
