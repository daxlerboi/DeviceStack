# DeviceStack

**Audio translation workstation — Mix once. Check everywhere.**

DeviceStack is a browser-based listening studio for auditioning one mix through a rack of modeled playback environments. Upload a bounce, press play, and switch profiles without restarting the audio.

## Current MVP

- Local audio upload and browser decoding (WAV, MP3, FLAC, AIFF, M4A where supported by the browser).
- Seven live DSP profiles: studio reference, car + subwoofer, open earbuds, sealed IEMs, phone speaker, laptop/TV, and AAC 128 approximation.
- Shared playback source with profile-specific parallel signal paths and short gain ramps for seamless switching.
- Waveform overview, click-to-seek, transport, output level and automatic profile cascade.
- Source peak, RMS and crest-factor snapshot; exportable mix notes.
- Audio is processed in the browser; no upload endpoint or server storage is used.

## Run locally

```bash
npm install
npm run dev
```

Build verification:

```bash
npm run build
```

## Important simulation limits

These profiles are adjustable listening-environment approximations, not exact emulations of named commercial hardware. Actual device response varies by model, fit, volume, room and listener. The AAC 128 profile in this MVP is a lightweight tonal/artifact approximation; it does **not** perform a standards-compliant AAC encode/decode roundtrip. True codec rendering and measured impulse-response profiles are planned for a later audio-pipeline phase.

## Roadmap

1. **Foundation + audible rack (current):** browser playback, upload, modeled profiles, live switching and basic source snapshot.
2. **Audio fidelity:** true AAC/Opus roundtrips, measured/parameterized profile schema, gain-matched renders and alignment tests.
3. **Playback workflow:** BPM/bar detection, beat-locked loops, hotkeys and more robust cascade scheduling.
4. **Translation analysis:** frequency-band deltas, stereo correlation, loudness and transient comparisons.
5. **One-Move Fix:** deterministic, reversible mix adjustments auditioned across the rack.
6. **Export + polish:** device-check pack, mix notes and deployment hardening.

## Privacy

The current version decodes and processes the selected audio locally in the browser. It does not send audio to an API or use uploads for model training.
