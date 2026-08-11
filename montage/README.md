# Cinematic beat-synced montage

Reproducible build for the 29.33s vertical montage cut from
`EA7E93C6-8DD4-49C1-9BA4-8ADCEEB07B8B.mp4` against `موسيقى_مرخصه.mp3`.

## Usage

```bash
# expects work/src.mp4, work/music.mp3
ffmpeg -i work/src.mp4 -vn -af apad -t 33.4 -ac 2 -ar 44100 work/srcaudio.wav
python3 build.py            # renders both versions into out/
python3 build.py music      # version A only
python3 build.py plan       # version B only
```

## Measured facts

Everything below came from `ffprobe` plus FFT analysis of the music, not from
assumptions.

### Source video — 720x1280, 30 fps, 33.37s

| what | when |
|---|---|
| burned-in music sticker (bottom) | 0.0 – 9.3s |
| audio stream ends (video continues silent) | 9.79s |
| hands reach up toward the hood | 18.8s |
| hood pulled over the head | 19.2 – 19.6s |
| **hood settled, face revealed** | **19.66s** |
| hooded, steady material | 19.7 – 33.37s |

The sticker is removed globally by `crop=622:1105:49:0` before any zoom, which
also tightens the framing (the source has dead space at the bottom).

### Music — 29.33s, stereo

Beat grid fitted by autocorrelation of the spectral-flux onset envelope:

* **130.10 BPM**, beat = 0.461190s
* **64 beats = 16 bars = 29.33s exactly** — the grid lands on the track length
  to the millisecond, confirming the fit.

Structure from low-band (35–140 Hz) energy:

| section | range |
|---|---|
| intro / groove | 0.00 – 18.5s |
| **breakdown — bass completely absent** | 18.5 – 21.90s |
| **THE DROP — kick attack measured at 21.896s** | **21.90s** |
| heavy outro | 21.90 – 29.33s |

The brief assumed the drop was at 0:05–0:06. There is no drop there: bass energy
across 4–6s is 0.17–0.30 (normalised), indistinguishable from the rest of the
first 18 seconds. What *is* at 5.81s is a bar downbeat (beat 12), which is
likely what was heard. The real drop is at 21.90s, after a full bass breakdown.

The brief also placed the hoodie shot at ~10s in the source. It is at 19.66s.

## The two versions

`build.py` renders both. The beat grid is anchored on the drop
(`beat(n) = 21.90 + (n-47) * 0.461190`) so the hero cut is frame-exact, and
every cut time is snapped to a whole frame so segments concatenate cleanly.

### Version A — `montage_music_sync.mp4` (recommended)

Follows the brief's four-phase shape, retimed onto the track's real structure:

| phase | timeline | content |
|---|---|---|
| calm | 0.00 – 3.91 | static open, fade in 0.3s |
| groove / build | 3.91 – 18.67 | 4-beat then 2-beat cuts, accelerating |
| breakdown / tension | 18.67 – 21.90 | long holds, creeping push-in, reach for hood |
| **drop** | **21.90** | hard cut to hood reveal + white flash + 1.28x punch-in |
| outro | 21.90 – 29.33 | 2-beat cuts of hooded material, fade out 1s |

This also maps 1:1 onto the source's own chronology — pre-hood footage fills the
pre-drop timeline, hooded footage fills the post-drop timeline, with no reuse.

### Version B — `montage_plan.mp4`

The brief followed literally: reveal at 5.76s, then 23 two-beat cuts to the end.
Because it spends the reveal 16 seconds early, the remaining 22.6s of timeline
has to be filled from 13.7s of hooded footage, so some shots are revisited at
different framings.

## Technical

* Colour grade: `contrast 1.15`, `saturation 0.90`, cool blue shadows via
  `colorbalance bs=0.14`. A `gamma 1.12` lift was added — the source is very
  dark, and +15% contrast alone crushed the shadows to black.
* Flash: brightness ramp decaying over 0.115s at the drop only.
* Zooms: static framings use a plain crop; moving zooms prescale to 1440x2560
  and use `zoompan` so the motion stays smooth.
* Audio: music at 0.88, original video audio at 0.17 under it, limited to 0.94
  for encode headroom. Peaks land at −0.2 dBFS.
* Output: H.264 high profile, CRF 19, yuv420p, faststart, AAC 192k.
