# Sofía — selected synthesis voice

- Provider: ElevenLabs.
- Voice: Sara Martin — Gentle and Layered.
- Voice ID: `ODO4sbmD3pTjhgRVVRP6`.
- Selection: supplied and confirmed by the user on 2026-09-21.
- Initial model recommendation: `eleven_multilingual_v2`; not yet auditioned by the application.

This records the character's voice choice, not a completed runtime media profile or permission
to spend. Account access to this voice, current account pricing and a test budget still need
verification before creating the versioned media profile and enabling generation. The provider
name-to-ID mapping was originally user-supplied; its later account check is recorded below.

On 2026-10-01 the authenticated hosting-server check confirmed a paid account but returned
`voice_not_found` for this ID. The exact account voice lookup did not list it. A fresh user
selection is pending; do not silently replace it with a similarly named library entry.

Do not place API keys here. Keep secrets in the ignored root `.env` or a secret manager.
Generic workflow code loads the eventual persisted media profile; it must not hard-code this ID.

See [voice setup](../../docs/VOICE_SELECTION.md) and
[speaking-video setup](../../docs/SPEAKING_VIDEO.md).
