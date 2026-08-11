#!/usr/bin/env python3
"""
Cinematic beat-synced montage builder.

Source video : src.mp4      720x1280, 30fps, 33.37s
Source music : music.mp3    29.33s, 130.10 BPM, 64 beats = 16 bars (exact)

Measured musical structure (see analysis in session):
    0.00 - 18.5   main groove
   18.5  - 21.90  BREAKDOWN (bass completely absent)
   21.90          THE DROP  (bass slams back in; kick attack measured at 21.896s)
   21.90 - 29.33  heavy outro

Beat grid is anchored on the drop so the hero cut is frame-exact:
    beat(n) = 21.90 + (n - 47) * BEAT
"""
import os, subprocess, sys, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "work")
SEG  = os.path.join(HERE, "seg")
OUT  = os.path.join(HERE, "out")

SRC   = os.path.join(WORK, "src.mp4")
SRCA  = os.path.join(WORK, "srcaudio.wav")   # source audio padded to full video length
MUSIC = os.path.join(WORK, "music.mp3")

FPS   = 30
BEAT  = 0.461190          # 130.10 BPM
DROP  = 21.90             # frame 657
MUSIC_DUR = 29.330

# base crop: kills the burned-in music sticker at the bottom and tightens the frame
BASE_W, BASE_H, BASE_X, BASE_Y = 622, 1105, 49, 0
FX, FY = 0.50, 0.42       # crop window position when zoomed (slightly high, favours the face)


def beat(n):
    return DROP + (n - 47) * BEAT


def snap(t):
    """snap a timeline value to a whole frame"""
    return round(t * FPS) / FPS


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        sys.stderr.write(" ".join(cmd) + "\n" + p.stderr[-3000:] + "\n")
        raise SystemExit(1)
    return p


def shot_filter(dur, z0, z1):
    """Video filter chain for one shot: sticker crop -> zoom -> 720x1280."""
    nf = max(1, round(dur * FPS))
    base = f"crop={BASE_W}:{BASE_H}:{BASE_X}:{BASE_Y}"
    if abs(z1 - z0) < 1e-6:
        # static framing: straight crop, no resampling wobble
        z = z0
        w = round(BASE_W / z) // 2 * 2
        h = round(BASE_H / z) // 2 * 2
        x = round((BASE_W - w) * FX)
        y = round((BASE_H - h) * FY)
        return f"{base},crop={w}:{h}:{x}:{y},scale=720:1280:flags=lanczos,setsar=1,fps={FPS}"
    # moving zoom: prescale 2x so zoompan has resolution to work with
    zexpr = f"{z0:.5f}+({z1 - z0:.5f})*on/{max(1, nf - 1)}"
    return (f"{base},scale=1440:2560:flags=lanczos,"
            f"zoompan=z='{zexpr}':d=1"
            f":x='(iw-iw/zoom)*{FX}':y='(ih-ih/zoom)*{FY}'"
            f":s=720x1280:fps={FPS},setsar=1")


def render_segments(name, edl):
    d = os.path.join(SEG, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    listing = []
    for i, (t0, t1, src, z0, z1, label) in enumerate(edl):
        dur = snap(t1) - snap(t0)
        nf = round(dur * FPS)
        out = os.path.join(d, f"{i:03d}.mp4")
        run(["ffmpeg", "-v", "error", "-y",
             "-ss", f"{src:.4f}", "-i", SRC,
             "-ss", f"{src:.4f}", "-i", SRCA,
             "-map", "0:v:0", "-map", "1:a:0",
             "-frames:v", str(nf),
             "-vf", shot_filter(dur, z0, z1),
             "-af", f"atrim=0:{dur + 0.05:.4f},aresample=44100,asetpts=N/SR/TB",
             "-c:v", "libx264", "-preset", "medium", "-crf", "14",
             "-pix_fmt", "yuv420p", "-r", str(FPS), "-fps_mode", "cfr",
             "-c:a", "pcm_s16le", "-ar", "44100", "-ac", "2",
             "-shortest", out])
        listing.append(out)
        print(f"  [{name}] {i:02d} {snap(t0):6.3f}->{snap(t1):6.3f} ({dur:5.3f}s, {nf:3d}f) "
              f"src {src:6.2f} z{z0:.2f}->{z1:.2f}  {label}")
    lf = os.path.join(d, "list.txt")
    with open(lf, "w") as f:
        for p in listing:
            f.write(f"file '{p}'\n")
    cat = os.path.join(d, "concat.mp4")
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lf,
         "-c:v", "libx264", "-preset", "medium", "-crf", "14", "-pix_fmt", "yuv420p",
         "-r", str(FPS), "-fps_mode", "cfr", "-c:a", "pcm_s16le", cat])
    return cat


def finish(concat, drop_t, fade_out_st, outfile):
    """Colour grade + white flash on the drop + fades + music mix."""
    grade = ("eq=contrast=1.15:saturation=0.90:gamma=1.12:brightness=0.020,"
             "colorbalance=rs=-0.06:gs=-0.015:bs=0.14:rm=-0.02:gm=0.0:bm=0.05:bh=0.02")
    fd = 0.115
    flash = (f"eq=eval=frame"
             f":brightness='if(between(t,{drop_t:.3f},{drop_t + fd:.3f}),"
             f"0.58*(1-(t-{drop_t:.3f})/{fd}),0)'"
             f":saturation='if(between(t,{drop_t:.3f},{drop_t + fd:.3f}),"
             f"0.90-0.40*(1-(t-{drop_t:.3f})/{fd}),0.90)'")
    vf = (f"[0:v]{grade},{flash},"
          f"fade=t=in:st=0:d=0.30,"
          f"fade=t=out:st={fade_out_st:.3f}:d=1.0,format=yuv420p[v]")
    # music carries the piece; original video audio sits underneath at ~17%.
    # headroom kept so the AAC encode never clips.
    af = (f"[1:a]volume=0.88[m];"
          f"[0:a]volume=0.17[o];"
          f"[m][o]amix=inputs=2:duration=first:weights=1 0.17:normalize=0,"
          f"afade=t=in:st=0:d=0.12,"
          f"afade=t=out:st={fade_out_st:.3f}:d=1.0,"
          f"alimiter=limit=0.94:level=disabled[a]")
    run(["ffmpeg", "-v", "error", "-y", "-i", concat, "-i", MUSIC,
         "-filter_complex", vf + ";" + af, "-map", "[v]", "-map", "[a]",
         "-t", f"{MUSIC_DUR:.3f}",
         "-c:v", "libx264", "-preset", "slow", "-crf", "19", "-profile:v", "high",
         "-pix_fmt", "yuv420p", "-r", str(FPS), "-fps_mode", "cfr",
         "-x264-params", "keyint=60:min-keyint=30",
         "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
         "-movflags", "+faststart", outfile])


# ----------------------------------------------------------------------------
# VERSION B  -- synced to the track's real structure (recommended)
#   calm -> groove -> breakdown/tension -> DROP at 21.90 -> hooded outro
# ----------------------------------------------------------------------------
def edl_music():
    b = beat
    e = []
    # -- phase 1: calm (0.00 -> b8 3.913)
    e.append((0.000,  b(4),  0.30, 1.00, 1.05, "calm open, resting"))
    e.append((b(4),   b(8),  2.60, 1.06, 1.11, "calm, hand at face"))
    # -- phase 2: groove / build (b8 -> b40 18.669)
    e.append((b(8),  b(12),  8.60, 1.00, 1.05, "direct look"))
    e.append((b(12), b(16), 10.10, 1.08, 1.13, "look to camera"))
    e.append((b(16), b(20), 12.30, 1.00, 1.05, "steady stare"))
    e.append((b(20), b(24), 13.40, 1.10, 1.15, "eyes down / up"))
    e.append((b(24), b(28), 14.90, 1.00, 1.06, "hand sweep"))
    e.append((b(28), b(32), 15.90, 1.06, 1.11, "hand at ear"))
    e.append((b(32), b(34),  4.10, 1.12, 1.12, "jump back, tight"))
    e.append((b(34), b(36), 11.20, 1.16, 1.16, "mouth open"))
    e.append((b(36), b(38), 16.60, 1.10, 1.10, "hand at head"))
    e.append((b(38), b(40), 13.00, 1.20, 1.20, "tight stare"))
    # -- phase 3: breakdown, bass gone -> hold + creeping push
    e.append((b(40), b(44), 12.60, 1.00, 1.08, "BREAKDOWN hold"))
    e.append((b(44),  DROP, 17.70, 1.08, 1.24, "reach for hood (tension)"))
    # -- phase 4: THE DROP + hooded outro
    e.append((DROP,  b(49), 19.64, 1.28, 1.28, ">>> DROP: hood reveal, punch-in"))
    e.append((b(49), b(51), 20.60, 1.10, 1.10, "hooded stare"))
    e.append((b(51), b(53), 24.20, 1.00, 1.05, "hooded, head turn"))
    e.append((b(53), b(55), 25.40, 1.14, 1.14, "hooded tight"))
    e.append((b(55), b(57), 26.60, 1.00, 1.06, "hooded wide"))
    e.append((b(57), b(59), 28.30, 1.16, 1.16, "hooded tight"))
    e.append((b(59), b(61), 30.60, 1.02, 1.08, "hooded"))
    e.append((b(61), MUSIC_DUR, 32.30, 1.10, 1.18, "final, fade out"))
    return [(snap(a), snap(bb), c, d, f, g) for a, bb, c, d, f, g in e]


# ----------------------------------------------------------------------------
# VERSION A  -- faithful to the written plan (hoodie reveal at ~5.8s)
# ----------------------------------------------------------------------------
def edl_plan():
    b = beat
    e = []
    # -- phase 1: calm 0.00 -> b4 (2.069)
    e.append((0.000, b(4),  0.30, 1.00, 1.00, "static calm open"))
    # -- phase 2: accelerating build b4 -> b12 (5.758)
    e.append((b(4),  b(7),  12.30, 1.00, 1.05, "build 1"))
    e.append((b(7),  b(9),  14.90, 1.04, 1.10, "build 2"))
    e.append((b(9),  b(11), 15.90, 1.08, 1.14, "build 3"))
    e.append((b(11), b(12), 17.60, 1.18, 1.18, "build 4 (fastest)"))
    # -- phase 3: the plan's drop at b12 = 5.758
    e.append((b(12), b(14), 19.64, 1.28, 1.28, ">>> DROP: hood reveal, punch-in"))
    # -- phase 4: 2-beat cuts to the end
    post = [(20.60, 1.10, 1.10), (21.10, 1.00, 1.00), (22.00, 1.14, 1.14),
            (23.00, 1.04, 1.04), (24.20, 1.00, 1.06), (25.10, 1.12, 1.12),
            (26.00, 1.02, 1.02), (27.00, 1.16, 1.16), (28.00, 1.00, 1.06),
            (29.00, 1.10, 1.10), (30.00, 1.04, 1.04), (31.00, 1.18, 1.18),
            (32.00, 1.06, 1.06), (19.80, 1.22, 1.22), (20.90, 1.08, 1.08),
            (24.60, 1.20, 1.20), (26.40, 1.00, 1.08), (28.60, 1.14, 1.14),
            (30.40, 1.04, 1.04), (31.60, 1.20, 1.20), (21.60, 1.10, 1.10),
            (25.60, 1.16, 1.16), (29.60, 1.02, 1.08)]
    n = 14
    for src, z0, z1 in post:
        e.append((b(n), b(n + 2), src, z0, z1, "post-drop beat cut"))
        n += 2
    e.append((b(n), MUSIC_DUR, 32.00, 1.10, 1.20, "final, fade out"))
    return [(snap(a), snap(bb), c, d, f, g) for a, bb, c, d, f, g in e]


if __name__ == "__main__":
    os.makedirs(SEG, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    which = sys.argv[1] if len(sys.argv) > 1 else "both"

    if which in ("both", "music"):
        print("=== VERSION B: synced to the real drop (21.90s) ===")
        edl = edl_music()
        cat = render_segments("music", edl)
        finish(cat, DROP, MUSIC_DUR - 1.0, os.path.join(OUT, "montage_music_sync.mp4"))
        print("  -> out/montage_music_sync.mp4\n")

    if which in ("both", "plan"):
        print("=== VERSION A: faithful to the written plan (drop at 5.76s) ===")
        edl = edl_plan()
        cat = render_segments("plan", edl)
        finish(cat, beat(12), MUSIC_DUR - 1.0, os.path.join(OUT, "montage_plan.mp4"))
        print("  -> out/montage_plan.mp4\n")
