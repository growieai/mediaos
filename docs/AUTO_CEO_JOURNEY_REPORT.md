# Auto / CEO creator journey

Implementation and activation date: 12 October 2026. The code in commit
`328b51a63f1fd74b1c7f4bd30287f1d9b5b7293c` is deployed to mediaos.growie.ai.
Deployment does not establish complete automatic video production or live posting.

The primary journey is **Create influencer → Create content → Publish → Analytics**.
An influencer's category, country, language, appearance and selected voice carry
forward. Technical research and source-entry tools remain optional.

## Implemented changes

- Auto mode requests the next qualified topic without a required topic field.
- CEO mode accepts one topic, or lets the user choose an exact saved suggestion.
  Entering a title is a search query, not proof of selecting a saved proposal.
- Mode and preferred output are saved before work starts. Each research cycle
  pins the exact profile revision. Saved stories restore that intent across
  cards, Home and workflow retrieval after later preference edits.
- Failed or blocked stories can start a fresh AI-assisted story rather than
  unexpectedly opening the manual source form. Historical workflows remain saved.
- Video stories display their full sourced outline, without presenting a text
  carousel preview as a finished video. Confirmed posts in Analytics open the
  actual published carousel rather than the original preferred output.
- Captured callbacks recheck workspace, permissions and exact revisions. Signing
  out or changing workspace cannot reopen another tenant's saved story.
- Valid concurrent appearance uploads no longer fail when Windows resolves the
  private root and long child path with different native prefixes. Both paths
  retain resolved containment, symlink/junction rejection and immutable hash checks.

## Database and allowance boundary

Migration 0039 extends guarded organization profile/cycle functions. Explicit
intent requires AUTO/CEO, VIDEO/CAROUSEL, the saved profile version and the
independent DETERMINISTIC execution policy. Historical omitted fields, immutable
records and hashes retain their original semantics. Replays use the original
cycle; changed payloads conflict instead of silently changing mode.

CEO topic suggestions carry the typed SUGGESTIONS discriminator and explicit
intent/version. A suggestions request cannot be mistaken for an entered topic or
a historical cycle. Selection still binds the exact verified saved proposal.

Migration 0040 adds prospective, immutable `workflow_output_purposes` records.
Only a newly bound, exact verified organization VIDEO request may create a
VIDEO_OUTLINE marker before research or committed usage. Runtime has tenant-scoped
SELECT access only; forced RLS and composite ownership constraints apply.
The immutable original CREATED audit event proves that creation occurred in the
binding transaction; client-supplied timestamps cannot grant an exemption.

A marked video outline does not consume carousel allowance and cannot render,
approve, export or publish as a carousel. Its eventual media execution keeps the
existing VIDEO reservation and duration checks. Converting to carousel requires
a new carousel story with its own QA, approval and allowance. No historical
workflow is reclassified or refunded. An outline is not a finished video and
does not reserve a video unit merely by doing deterministic research.

## Remaining outcome and deployment requirements

This is a mode-and-handoff implementation, not continuous automatic finished-video
production. The existing video path still requires exact human content/script
review before paid generation and exact final-media review afterward. A separate
private preparation coordinator, bounded standing generation authorization and
final review bundle are needed to offer automatic preparation with only one
final human review. No agent is allowed to approve its own work.

Automatic factual discovery currently covers configured Business/Spain official
sources. Other countries/categories need reviewed source coverage or a separately
validated creative workflow. Topic ranking does not guarantee virality.

Connected publishing currently supports Instagram images/carousels. Video posting
connectors and their live platform acceptance remain pending. Analytics shows
saved verified observations; missing metrics remain unknown.

The authorized PEM and `ubuntu` SSH login work; that account still has no sudo
or Docker access. The owner opened EC2 Session Manager, where `ssm-user` and
sudo UID 0 were verified. This supplies a one-time administration path without
granting new SSH permissions. A reviewed, hash-verified read-only preflight
confirmed the separate `mediaos-standalone` project, schema 0038 and thirteen
containers, including nine outside Media OS. Its private receipt was verified
against the digest printed in the administrator terminal. Existing unknown
provider outcomes remain preserved; they must not be retried by deployment.

Both Docker images were built on the server from a Git archive of that exact
commit, with pinned image IDs and matching revision labels. Before activation,
a quiesced standalone PostgreSQL custom dump and the renders/media/social asset
roots were backed up, checksummed and checked with the existing schema-2 backup
validator. Files and directories were flushed before migration. The reviewed
activation command applied 0039 and 0040, then replaced only API and console.
Nine other Growie containers, including intentionally stopped containers, and
the Media OS PostgreSQL and ingress containers retained their identities, image
IDs, running states and start times. Historical row counts, workflow states,
asset hashes and the unresolved character attempt remained unchanged.

The existing approved ADMIN token stayed on the server and was used only for
authenticated GET checks. Readiness reports schema 0040; workspace/catalog
contracts validate and the runtime mode, capabilities and integration flags
match their pre-deployment values. Runtime environments, mounts, networks,
resource limits and security options also match their previous configurations.
The public sign-in page loads and an anonymous workspace visit redirects there.
Typed server responses confirm the owner portrait availability after the allowance
renewal described below. Signed-in customer browser clicks and actual paid portrait
or finished-video generation have not been demonstrated in this activation.

The root-private activation receipt is
`/etc/mediaos/activation-auto-ceo-328b51a/activation.json`, with SHA256
`dacdbb4bbdae6d65d16105388e2bc58ef5b0313947bc4bc8865c1198d1bb1e66`.
The backup manifest SHA256 is
`1dfe73c26d515b5be51c72328f5562ee27db20bb42625b297bf68510a06a3f81`.
An initial activation attempt stopped before changing services or schema because
the previous isolated Docker configuration directory existed. A reviewed repair
used a fresh root-protected path; no directory was deleted or permission expanded.
No provider generation, payment or publishing occurred during this activation.
Hosted CI for this new commit has not been verified.

## Appearance availability diagnosis

The live read-only checks found that all nine saved influencers lacked generation
availability because the enabled test-spending policy expired on 8 October.
The portrait flag, Gemini configuration, current price review and registered
owner's ADMIN membership and billing exemption were already valid. One historical
portrait has an UNKNOWN_OUTCOME, which separately prevents another attempt for
that influencer. Funded provider accounts do not renew an expired platform policy.

After explicit owner approval, a reviewed one-time maintenance transaction appended
spending-policy version 2 in the same standalone tenant. Its $10 UTC-day test ceiling
expires at 23:59 UTC on 12 October (05:29 IST on 13 October), before the next counter
reset. The original combined reservation checks still count usage across policy
revisions. The original expired policy, uncertain job and guarded historical counts
were preserved. The operation changed no runtime permissions or execution flags and
started no provider job. Its private receipt SHA256 is
`0ec9b82a8d47efa7f434cd49d395ccc5e0b1bd2549cf2281fbed5f5b820890de`.
Two additional disposable PostgreSQL tests passed: actual typed policy validation,
successful policy append/replay without duplicates, wrong-baseline rollback and
unchanged uncertain-job/history checks. This operational timebox is not a recurring
customer generation allowance or evidence of a finished generated portrait/video.

The follow-up authenticated read-only check at 17:36 UTC returned
`generation_available=true` and `OWNER_INCLUDED` offers for all nine influencers.
Eight have no unresolved appearance attempt. The ninth still has UNKNOWN_OUTCOME;
the client correctly keeps that influencer's new-generation button disabled until
the existing attempt is resolved. Refresh Appearance to load the new allowance.
No paid generation was initiated during diagnosis, renewal or verification.

## Verification

The frozen frontend passes 902 tests, TypeScript and the production build.
Backend Ruff lint and formatting pass (314 files), and mypy passes for 172 source
files. All 100 backend test modules pass: 3,294 passed, three Windows filesystem
and POSIX-permission skips,
zero failures and zero errors. They ran serially in ten fresh-process groups,
each migrating the disposable PostgreSQL database from zero through 0040. This
kept local memory pressure bounded without dropping tests or changing security
timeouts. The original single-process run hit a password-verification timeout;
all 36 unchanged authentication tests passed in isolation and in the grouped run.
The three skipped filesystem/permission cases also passed in an isolated Linux
container using the actual built API image, without network or database access.
Normal tests use recorded sources, synthetic provider receipts and only disposable
`mediaos_test`; they do not prove real output quality, paid provider access or
hosted signed-in acceptance.

Independent reviews found and fixed strict UUID parsing in workspace loading,
malformed mode values, captured cross-tenant callbacks, incorrect confirmed-post
format restoration, missing explicit execution policy, CEO suggestion billing,
preserving the original render guard identity and a cross-connection advisory-lock
self-deadlock. Concurrent and negative regressions cover these boundaries.
The full-suite appearance race reproduced an UNSAFE_CHARACTER_PATH rejection;
the native-path fix passes five independently seeded concurrency cases and 42
character unit cases, including resolved-escape and symlink/junction denials.

## Local commands

Use the standalone environment in LOCAL_DEVELOPMENT.md. Run backend commands
from `backend`:

```powershell
.venv/Scripts/python.exe -m app.admin migrate
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m ruff check app tests migrations
.venv/Scripts/python.exe -m ruff format --check app tests migrations
.venv/Scripts/python.exe -m mypy app
```

From `apps/console`, run `npm test`, `npm run typecheck`, then `npm run build`.
Restart the local API/console after migration and build. Keep live execution flags
off during fixture verification. Do not substitute the hosted or Growie database.
