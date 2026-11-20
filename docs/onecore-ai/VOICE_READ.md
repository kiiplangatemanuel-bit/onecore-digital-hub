# OneCore AI voice read

OneCore AI answers can be read aloud from the authenticated AI workspace using the browser's built-in Speech Synthesis API.

## User controls

- **Read aloud** starts playback for an individual assistant response.
- **Pause** and **Resume** control the current response.
- **Stop** cancels playback.
- The selected conversation language is mapped to a locale hint where available (including English and Kiswahili for Kenya).
- Markdown code fences and URLs are omitted/reduced before speech so long source listings are not read verbatim.

## Privacy and architecture

Voice read is client-side text-to-speech. The browser receives only the answer it already rendered and synthesizes speech locally using voices available on the user's device/browser. There is no audio upload, additional AI provider request, speech database, or new production database dependency. Existing API authorization and tenant filtering remain the authority for which answer text the user can see and hear.

## Compatibility and fallback

Speech synthesis availability and voice quality depend on the browser, operating system and installed voices. If the browser does not support `speechSynthesis`, the UI explains that an updated supported browser is required; the written answer remains available. Locale hints do not guarantee that a matching voice is installed.

## Acceptance checks

1. An assistant response displays a Read aloud control; user messages do not.
2. Starting playback speaks the selected assistant response.
3. Pause, Resume and Stop work and update the accessible playback status.
4. Starting another response cancels the previous utterance through the browser speech queue.
5. The control uses the response language when present, otherwise the current conversation language.
6. No audio or answer text is sent to a separate speech service.
7. Unsupported browsers retain the complete written answer and show a clear fallback message.
8. Verify on Android Chrome and desktop Chrome/Edge, with and without a voice installed for the selected locale.

This is voice reading of AI responses, not live voice conversation or speech-to-text input.
