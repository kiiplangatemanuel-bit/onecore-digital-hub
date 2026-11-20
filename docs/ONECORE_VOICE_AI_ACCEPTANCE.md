# OneCore Voice AI — Device and language acceptance

This checklist is required before enabling `INTEGRATION_AI_VOICE_ENABLED` in production. Automated source tests do not replace physical-device microphone and speaker acceptance.

## Test environment

- Use a staging OneCore API and staging organization; do not use production data for voice QA.
- Configure a provider that supports OpenAI-compatible `/audio/transcriptions` and `/audio/speech`.
- Set `INTEGRATION_AI_ENABLED=true`, `INTEGRATION_AI_VOICE_ENABLED=true`, `AI_STT_MODEL`, `AI_TTS_MODEL`, `AI_TTS_VOICE` and optionally `AI_TTS_VOICE_SW` in the staging API service only.
- Ensure the browser uses HTTPS; microphone capture is unavailable in insecure contexts except localhost.
- Use test accounts with different organizations and branch scopes.

## Device matrix

| Device / browser | Microphone permission | Recording and upload | Transcription | MP3 playback | Result |
|---|---|---|---|---|---|
| Android 13 Chrome (physical device) | Pending | Pending | Pending | Pending | Not yet physically tested |
| Android 13 Edge (physical device) | Pending | Pending | Pending | Pending | Not yet physically tested |
| Desktop Chrome (Windows/macOS/Linux) | Pending | Pending | Pending | Pending | Not yet physically tested |
| Desktop Edge (Windows) | Pending | Pending | Pending | Pending | Not yet physically tested |
| Desktop Firefox | Pending | Pending | Pending | Pending | Not yet physically tested |
| Desktop Safari (macOS) | Pending | Pending | Pending | Pending | Not yet physically tested |

For each row, test first-time permission grant, permission denial, revocation while using the page, mute/no-input, a 3–10 second recording, a longer recording near the configured size cap, network interruption, API timeout, and playback interruption. Confirm the microphone tracks stop after recording and when navigating away.

## Language and pronunciation script

Run each phrase through speech-to-text and text-to-speech. Keep the recognized transcript and provider/model metadata in the staging QA record, but do not place raw recordings or personal data in tickets.

### English

- Recognition phrase: “Good morning. Please show me the employee attendance summary for this week.”
- Generated speech phrase: “Good morning. Your employee attendance summary is ready. Three approvals are waiting for review.”

### Kiswahili

- Recognition phrase: “Habari za asubuhi. Tafadhali nionyeshe muhtasari wa mahudhurio ya wafanyakazi wa wiki hii.”
- Generated speech phrase: “Habari za asubuhi. Muhtasari wa mahudhurio ya wafanyakazi uko tayari. Kuna maombi matatu yanayosubiri ukaguzi.”

A fluent Kiswahili speaker must review the generated audio for intelligibility, natural stress, names, numbers and business vocabulary. If the configured provider voice cannot pronounce Kiswahili reliably, do not enable voice replies in Kiswahili; select a verified provider voice or keep that language's spoken output disabled.

## Authorization and audit acceptance

- A signed-in user with an active organization membership can transcribe and synthesize only under that organization context.
- Missing/invalid organization context is rejected by the existing membership dependency.
- A user without the OneCore AI entitlement or create permission is denied.
- A branch ID outside the user's branch scope is rejected before any provider call.
- The browser cannot call the provider directly and never receives provider credentials.
- Audit events `onecore_ai.voice.transcribed` and `onecore_ai.voice.generated` are present with organization, actor, action and metadata.
- Usage rows record request type, provider/model and byte count; raw audio and transcript text are absent from audit details and usage rows.
- Cross-organization attempts do not return transcripts or generated audio.
- Verify access using two staging organizations and at least one branch-restricted user.

## Exit criteria

Mark each device and language test as Pass/Fail with device model, OS/browser version, provider/model, test date and tester. Do not enable the production flag until Android and desktop recording/playback pass, English and Kiswahili are reviewed by fluent speakers, authorization/audit checks pass, and the provider's data-processing terms are approved by the organization.
