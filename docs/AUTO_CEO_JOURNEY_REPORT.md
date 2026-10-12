# Auto / CEO creator journey

Implementation date: 12 October 2026. This report concerns this checkout; it is
not evidence that the new journey has been deployed to mediaos.growie.ai.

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

The earlier user-approved ADMIN-token check kept the token on the server and
never displayed it. Direct readiness/workspace requests returned 404, so that
check did not establish hosted readiness. Backup, activation, migration and
authenticated acceptance for this release remain pending. No provider generation,
payment or publishing is claimed for this release.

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
