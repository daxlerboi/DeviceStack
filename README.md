# DeviceStack

**Audio translation workstation — Mix once. Check everywhere.**

DeviceStack lets you audition a master through modeled playback environments, import measured impulse responses, and run a real AAC encode/decode roundtrip. The listening experience is the primary feature; analysis is supporting context.

## What is implemented

- Browser-local master upload and decoding.
- Continuous playback with live profile switching and short linear output crossfades (avoids the correlated-signal level bump of equal-power fades).
- Conservative generic checks for car, open-fit earbuds, bass-tilted IEMs, small phone speakers and laptop speakers. These are explicitly illustrative archetypes, not measured hardware profiles.
- Import a mono/stereo WAV impulse response (up to 10 seconds) as a custom convolution profile. This is the path to more accurate speaker/room/cabin checks when you have a properly measured IR.
- Optional real AAC-LC 128 kbps encode/decode render through the FFmpeg service. The decoded output is cross-correlation aligned to the original PCM and padded/trimmed to the original frame count before browser audition.
- Full-file, all-channel sample peak/RMS/crest snapshot.
- Optional FFmpeg EBU R128 measurement endpoint for integrated LUFS, loudness range and true peak (dBTP); results are separate from sample peak/RMS.

## Run the web app

```bash
npm install
cp .env.example .env
npm run dev
```

## Run the optional codec service

Requires Python 3.12 and FFmpeg.

```bash
cd backend
python -m venv .venv
# Activate the environment, then:
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Set `VITE_API_BASE_URL=http://localhost:8000` in the root `.env` file, then restart Vite. The AAC card sends a temporary float-PCM WAV to `/api/codec/aac128`; the service encodes AAC-LC at 128 kbps, decodes it, aligns the result, returns WAV, and removes its temporary response file after delivery.

For deployment, build the frontend normally and deploy `backend/Dockerfile` as a separate service. Set `VITE_API_BASE_URL` to that service's HTTPS URL at frontend build time and set `CORS_ORIGINS` on the API to the exact frontend origin(s).

## Accuracy: what the profiles mean

There is no universal response curve for “earbuds”, “IEMs”, “car audio” or “phone speakers”. Headphone target research finds no single universally preferred target; measured responses also depend on the measurement fixture and fit. DeviceStack therefore does not present generic presets as exact hardware emulations.

For a more accurate speaker/room/cabin simulation, import a measured impulse response captured for the relevant loudspeaker, room/cabin, microphone and listening position. For headphones and earbuds, use a model-specific response measured on a documented ear simulator/fixture, with the appropriate target and compensation method; a generic room IR is not a substitute.

The neutral reference is the unprocessed uploaded master, not a claim that the user's actual monitoring chain is calibrated. Generic EQ presets are intentionally restrained and are intended only as broad translation stress checks.

## Important limits

- An impulse response only models the linear time-invariant part of a system. Nonlinear speaker distortion, excursion limits, dynamic compression, playback-level dependence, fit/leakage, ANC/DSP and spatial/binaural effects are not fully represented by a single IR.
- The current generic car/earbud/IEM/phone/laptop profiles remain approximate archetypes until replaced by device-specific measurements.
- AAC 128 is a genuine FFmpeg AAC-LC encode/decode render when the optional API is configured. It is not an exact model of every streaming service's encoder, loudness processing or delivery chain.
- The optional standards analysis uses FFmpeg's `loudnorm` filter (EBU R128 / ITU-R BS.1770 family) to measure integrated LUFS, LRA and true peak. It is measurement only, not a mastering validator or loudness normalizer. The browser-only peak/RMS snapshot is not a substitute.
- The app can now level-match one selected non-codec profile at a time: it renders that exact Web Audio profile offline, measures the rendered result through FFmpeg loudnorm, and applies a per-profile trim relative to the neutral source. Matching is capped by a -1 dBTP peak ceiling and a safe trim range. It requires the optional analysis backend and is limited to six-minute tracks to avoid excessive browser memory use. This is a loudness-matched audition aid, not proof that the modelled device response is accurate.
- The profile match is a full-track integrated-loudness comparison, not a short-window or RMS approximation. For a fair comparison, run the match for each profile you intend to audition. The AAC codec profile is not included in this control yet. Generic profile curves are illustrative and must not be used to certify a mix.
- The AAC and standards-analysis requests temporarily send decoded master PCM to the configured API. Other profile playback and IR convolution remain in the browser. No audio is retained intentionally after the request completes. Before exposing the codec API publicly, add authentication or platform-level rate limiting; CORS alone is not access control.

## Research basis

- FFmpeg `loudnorm` implements EBU R128 loudness measurement and true-peak analysis, with true-peak detection upsampled to 192 kHz in dynamic mode: https://ffmpeg.org/ffmpeg-filters.html#loudnorm
- ITU-R BS.1770-5 specifies algorithms for programme loudness and true-peak measurement: https://www.itu.int/rec/R-REC-BS.1770-5-202311-I
- AutoEq provides a maintained open-source workflow and measurement/target corpus for model-specific headphone response work; DeviceStack does not bundle its measurement files because the underlying measurement sources have distinct provenance and terms: https://github.com/jaakkopasanen/AutoEq
- libebur128 is an MIT-licensed open-source EBU R128 implementation with integrated loudness, loudness range and true-peak support; useful as an independent future cross-check: https://github.com/jiixyj/libebur128
- AES research comparing headphone target response curves: https://aes.org/publications/elibrary-page/?id=16768
- Sonarworks' research review of headphone measurement and target variability: https://www.sonarworks.com/blog/research/white-paper
- Apple's AAC encoding background describes priming/encoder delay and padding: https://developer.apple.com/documentation/quicktime-file-format/background_aac_encoding

## Tests

Frontend build:

```bash
npm run build
```

Codec alignment unit test:

```bash
cd backend
pytest
```
