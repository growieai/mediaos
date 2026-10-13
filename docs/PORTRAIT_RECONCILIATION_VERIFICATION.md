# Ananya portrait reconciliation — 13 October 2026

## Deployed foundation

Source commit `28a37fb86b087d3d74b461d0b8529baebae140c9` is deployed to the
standalone Media OS API and console with schema `0041`.

Migration `0041` adds immutable tenant-scoped reconciliation and replacement records.
The original uncertain portrait run, job, reservation and unknown actual charge remain
unchanged. A separately owned replacement is single-use, revision-pinned and subject
to both the ordinary spending policy and a combined original-plus-replacement ceiling.
Approval still requires the exact decoded portrait and separate human identity checks.

Administrative maintenance uses the existing separate migration role and an exact
owned-run context. It creates no browser session or token, changes no user permissions,
and cannot use a read-only service token to perform reconciliation or generation.

The console follows the validated replacement lineage and continues to load the
private image through authenticated tenant endpoints. Size, SHA-256, browser decoding
and exact dimensions must pass before human review becomes available. Loading or
retrying a preview cannot generate another portrait, approve it or start a video.

## Verification performed

- 925 frontend tests, TypeScript and the production standalone build passed.
- 177 focused backend tests passed, including new PostgreSQL reconciliation tests,
  reserved-worker tests and existing portrait/API/invariant coverage.
- An empty disposable PostgreSQL database migrated through `0041` successfully.
- Full backend Ruff checks and formatting passed for 317 files; MyPy passed for all
  172 application source files.
- Two independent source reviews found no remaining material finding.
- Both real server Docker builds passed with the exact source revision label.
- Activation followed a quiesced, checksummed database and media backup, migrated
  only `0040` to `0041`, and changed only the API and console image pins.
- Existing configuration, policies, billing usage, saved artifacts and uncertain
  attempt fingerprints remained unchanged through activation. Protected containers,
  including the separate Growie services, remained unchanged.
- Authenticated readiness and workspace response-contract checks passed.

API image: `sha256:ad59605d219420bcdc6c93cf25fd08491cb953fd785e5e3aa215cfcad2cbe9b6`.
Console image: `sha256:ef94f17cc9bbf44175d37638988dff6ca94e6e01fb5e724f826c5bb1707947af`.
Build receipt SHA-256: `8897c6f2ec49e9ad31002236176a9d5c7204a79e74a61430953795c51327bb22`.
Activation receipt SHA-256: `7ebae63175d8f2c15bae7a17fe6836a81b58068a9a4330e6c19b058ff6f250c1`.
Backup manifest SHA-256: `8f5a62b256f08929142da9199fd4004d3aa4b602ad1ef85c301dbace4ce8d707`.

## Authorized one-use execution

The user requested reconciliation and one portrait replacement within the existing
$10 total test limit. Read-only preflight found $4.20 reserved since the original
test policy's creation and no new reservation on the next UTC day. That $4.20 is
retained; a day change does not turn the remaining allowance into a new $10 budget.
The planned replacement reserves at most $4.20, bringing the combined ceiling to
$8.40 within the original $10. Reservations are conservative limits, not proof of
actual provider charges. The original actual charge remains unknown.

The reviewed one-use worker commits its reservation before the provider request,
holds the exact character execution lock, records an exclusive durable submission
marker, stores a validated PNG and typed usage receipt before guarded completion,
and leaves success in `AWAITING_APPROVAL`. An existing attempt, timeout or ambiguous
provider result cannot automatically replay the paid request. Failures expose only
allowlisted categories and validated rejection stages.

The frozen operational runner passed 21 offline tests, Ruff, formatting and compilation.
The separate read-only delivery helper passed 10 offline contract tests. An independent
review of the exact staged worker, launcher and delivery helper found no remaining
material finding. Staging these scripts through the approved SSH connection does not
execute them or make a provider call.

Frozen worker SHA-256: `0748e4fbbb2a3b888c4cd672e62a58cef08c7c701c61bad6663a3945280386f9`.
Launcher SHA-256: `d110abd9167558f2a8f4befa399c88f1a31c5073b31e40762a5c4a6dfc58babf`.
Read-only delivery helper SHA-256: `a7800f1151d5bcfec21fd8bdc972093cb63363788b92f5c229e6b68de2f764b7`.

The original expired allowance is not rewritten or refunded. Any narrowly bounded
continuation retains the original reservation and all cross-family spending guards.
The one-use maintenance process neither approves the portrait nor creates or publishes
content. Provider credentials remain in the server's private environment.

## Live execution status

The paid replacement has **not yet been executed**. AWS signed out the existing
maintenance console session after activation. The user was asked to restore that
session and to sign in to the separate Media OS review tab for an on-screen check.
No paid call, reconciliation write, replacement reservation or human approval has
been claimed as complete. The original failed attempt remains intact.

A read-only helper is prepared to verify the saved replacement lineage and the exact
private PNG's size, hash and decoded dimensions through both API and console endpoints.
It will save no image binary and use the existing administrator token only for GET
requests on the server. Component tests cover the human review controls; a successful
live portrait and signed-in browser check still need actual execution.

Hosted CI, public publication of this commit, a finished video and social publication
were not performed as part of this slice.
