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

## Production deployment

**Deploy the Vite frontend to Vercel and the FastAPI/FFmpeg backend as a separate Docker web service. Do not import the backend as a Vercel Function or route audio uploads through Vercel.**

This split is intentional. DeviceStack sends decoded PCM WAV files to the API and receives a rendered WAV back. Vercel Functions have a 4.5 MB default request-body limit (20 MiB only with a Pro/Enterprise opt-in and additional configuration), which is too small for many normal audio tracks. Function responses also have a 4.5 MB limit unless streamed. The existing backend Dockerfile installs both FFmpeg and FFprobe, so it should run on a Docker-capable service such as Render.

### 1. Vercel frontend

- Import this repository as a **single Vite project**, not as a multi-service project.
- Set the Root Directory to `./`.
- Use the Vite framework preset. The root `vercel.json` builds `dist` and sends client-side routes to `index.html`.
- Add the environment variable `VITE_API_BASE_URL` to the Vercel project. Set it to the backend's public HTTPS origin, with no trailing slash (for example, `https://your-devicestack-api.onrender.com`).
- Set the variable for every deployment environment you use (Production and Preview as appropriate). Vite embeds this value at build time, so redeploy after changing it.

### 2. Backend Docker service

Create a separate Docker web service from this same repository:

- Docker context: repository root.
- Dockerfile path: `backend/Dockerfile`.
- Health check path: `/health`.
- Set `CORS_ORIGINS` to the exact Vercel frontend origin(s), comma-separated if needed (for example, `https://devicestack.vercel.app`). Do not include a path or trailing slash.
- Keep the service's generated HTTPS URL and use that exact origin as `VITE_API_BASE_URL` in Vercel.

The API must be publicly reachable by the browser because the browser calls it directly. CORS is not authentication. The service now applies a small per-IP in-process request limit (10 expensive requests per minute per worker), caps uploads at 100 MB, probes audio metadata before processing, and restricts AAC input to WAV containers. This is a baseline abuse-control layer, not strong authentication or a distributed rate limiter: for a public production launch, also enable platform-level rate limiting and/or an authenticated gateway. If running multiple workers, configure limits at the platform edge because in-process counters are worker-local. The API uses temporary files only; do not rely on local disk for persistent storage.

### 3. Verify both sides

After both services are deployed:

1. Open `https://your-backend-domain/health` and confirm it returns `ok: true` and `ffmpeg: true`.
2. Open the Vercel frontend and upload a short stereo WAV.
3. Run standards analysis and confirm the LUFS/LRA/true-peak result appears.
4. Select AAC 128 and confirm the decoded AAC profile plays.
5. Test a longer file and confirm the service handles the upload and response without a timeout or memory failure.

The frontend remains useful without the backend: browser-local playback, profile switching, custom impulse responses and sample peak/RMS analysis continue to work. AAC rendering, EBU R128 analysis and backend-assisted level matching require the separate API.

## Accuracy: what the profiles mean

There is no universal response curve for “earbuds”, “IEMs”, “car audio” or “phone speakers”. Headphone target research finds no single universally preferred target; measured responses also depend on the measurement fixture and fit. DeviceStack therefore does not present generic presets as exact hardware emulations.

For a more accurate speaker/room/cabin simulation, import a measured impulse response captured for the relevant loudspeaker, room/cabin, microphone and listening position. For headphones and earbuds, use a model-specific response measured on a documented ear simulator/fixture, with the appropriate target and compensation method; a generic room IR is not a substitute.

The neutral reference is the unprocessed uploaded master, not a claim that the user's actual monitoring chain is calibrated. Generic EQ presets are intentionally restrained and are intended only as broad translation stress checks.

## Important limits

- An impulse response only models the linear time-invariant part of a system. Nonlinear speaker distortion, excursion limits, dynamic compression, playback-level dependence, fit/leakage, ANC/DSP and spatial/binaural effects are not fully represented by a single IR.
- The current generic car/earbud/IEM/phone/laptop profiles remain approximate archetypes until replaced by device-specific measurements.
- AAC 128 is a genuine FFmpeg AAC-LC encode/decode render when the optional API is configured. It is not an exact model of every streaming service's encoder, loudness processing or delivery chain.
- The optional standards analysis uses FFmpeg's `loudnorm` filter (EBU R128 / ITU-R BS.1770 family) to measure integrated LUFS, LRA and true peak. It is measurement only, not a mastering validator or loudness normalizer. The browser-only peak/RMS snapshot is not a substitute.
- The app can level-match one selected profile at a time. Generic Web Audio profiles are rendered offline; the AAC profile measures its actual decoded AAC render. FFmpeg loudnorm measures the result and the app applies a per-profile trim relative to the neutral source. Matching is capped by a -1 dBTP peak ceiling and a safe trim range. It requires the optional analysis backend. Generic offline renders are limited to six-minute tracks to avoid excessive browser memory use; AAC uses the backend's 20-minute duration ceiling and upload-size limit. This is a loudness-matched audition aid, not proof that the modelled device response is accurate.
- The profile match is a full-track integrated-loudness comparison, not a short-window or RMS approximation. For a fair comparison, run the match for each profile you intend to audition. AAC matching measures the decoded AAC render rather than re-encoding it. Generic profile curves are illustrative and must not be used to certify a mix.
- The AAC and standards-analysis requests temporarily send decoded master PCM to the configured API. Backend rate limiting is per source IP and process; it is intended as a baseline guardrail, not a substitute for an authenticated gateway or platform-level distributed rate limiting. Other profile playback and IR convolution remain in the browser. No audio is retained intentionally after the request completes.

## Research basis

- FFmpeg `loudnorm` implements EBU R128 loudness measurement and true-peak analysis, with true-peak detection upsampled to 192 kHz in dynamic mode: https://ffmpeg.org/ffmpeg-filters.html#loudnorm
- ITU-R BS.1770-5 specifies algorithms for programme loudness and true-peak measurement: https://www.itu.int/rec/R-REC-BS.1770-5-202311-I
- AutoEq provides a maintained open-source workflow and measurement/target corpus for model-specific headphone response work; DeviceStack does not bundle its measurement files because the underlying measurement sources have distinct provenance and terms: https://github.com/jaakkopasanen/AutoEq
- libebur128 is an MIT-licensed open-source EBU R128 implementation with integrated loudness, loudness range and true-peak support; useful as an independent future cross-check: https://github.com/jiixyj/libebur128
- AES research comparing headphone target response curves: https://aes.org/publications/elibrary-page/?id=16768
- Sonarworks' research review of headphone measurement and target variability: https://www.sonarworks.com/blog/research/white-paper
- Apple's AAC encoding background describes priming/encoder delay and padding: https://developer.apple.com/documentation/quicktime-file-format/background_aac_encoding

## Tests

Frontend build and unit tests:

```bash
npm run build
npm run test -- --run
```

Codec alignment unit test:

```bash
cd backend
pytest
```
