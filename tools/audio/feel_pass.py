"""Feel pass candidates: front-loaded action cues, a weightier Electrocute, alternates
for the most repeated cues, and original Gaze beam sounds.

Writes ONLY to art/audio/candidates/feel-pass/. Nothing in art/audio/source, the Wwise
project or the shipped bank changes, so check_bank.py and the pinned validations still
describe the released bank. Promotion into the bank is a separate, listened-to step
(see art/audio/candidates/feel-pass/README.md).

Original deterministic synthesis, mono PCM16 at 48 kHz, no third-party audio.

    python tools/audio/feel_pass.py            # candidates + manifest + audition WAVs
"""
from pathlib import Path
import json
import math
import sys
import wave
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from synthesize_sfx import ROLES, band_noise, synth  # noqa: E402  (existing recipes, reused for alternates)

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "art/audio/source"
OUT = ROOT / "art/audio/candidates/feel-pass"
RATE = 48000


# --------------------------------------------------------------------------- helpers
def clock(duration):
    n = round(duration * RATE)
    return n, np.arange(n) / RATE


def crackles(n, t, rng, centers, low=1300, high=7500, width=(.0012, .003)):
    """Short rounded discharges at the given times."""
    crisp = band_noise(n, rng, low, high)
    out = np.zeros(n)
    for center in centers:
        out += crisp * np.exp(-((t - center) / rng.uniform(*width)) ** 2) * rng.uniform(.6, 1.3)
    return out


def finish(signal, peak, attack=.002, release=.045):
    """Remove DC, shape the ends to exact zero, normalise to the peak ceiling."""
    n = len(signal)
    t = np.arange(n) / RATE
    duration = n / RATE
    signal = signal - np.mean(signal)
    signal *= np.minimum(1, t / attack) * np.clip((duration - 1 / RATE - t) / release, 0, 1)
    signal *= peak / max(np.max(np.abs(signal)), 1e-8)
    return signal


def loudness(signal, rms_dbfs, max_peak):
    """Level by RMS (how loud it reads), capped by a peak ceiling. Sparse, snappy cues that are
    only peak-matched to the swells they replace come out several dB quieter."""
    gain = 10 ** (rms_dbfs / 20) / max(math.sqrt(np.mean(signal ** 2)), 1e-9)
    return signal * min(gain, max_peak / max(np.max(np.abs(signal)), 1e-9))


def repitch(signal, cents):
    """Resample by a few cents: the cheap, artefact-free variation for short one-shots."""
    ratio = 2 ** (cents / 1200)
    n = max(8, round(len(signal) / ratio))
    return np.interp(np.arange(n) * ratio, np.arange(len(signal)), signal, right=0.0)


def read_source(name):
    with wave.open(str(SOURCE / (name + ".wav")), "rb") as stream:
        assert stream.getparams()[:3] == (1, 2, RATE), name
        return np.frombuffer(stream.readframes(stream.getnframes()), dtype="<i2").astype(float) / 32768


# ------------------------------------------------------------- front-loaded action cues
def arc_step_start(seed):
    """The snap is at the input; the air trails across the 0.55 s step instead of swelling."""
    rng = np.random.default_rng(seed)
    n, t = clock(.42)
    snap = 1.6 * crackles(n, t, rng, [.003, .009, .020, .036])
    whoosh = .55 * band_noise(n, rng, 500, 4500) * np.exp(-t * 9) * (1 - np.exp(-t / .004))
    push = .8 * np.sin(2 * np.pi * (150 * t - 140 * t * t)) * np.exp(-t * 20)
    return loudness(finish(.9 * snap + 1.3 * whoosh + push, .20), -31.0, .30)


def spear_throw(seed):
    rng = np.random.default_rng(seed)
    n, t = clock(.34)
    snap = 1.5 * crackles(n, t, rng, [.002, .007, .015, .030, .050])
    whip = .6 * band_noise(n, rng, 900, 6000) * np.exp(-t * 14)
    body = .9 * np.sin(2 * np.pi * (190 * t - 200 * t * t)) * np.exp(-t * 18)
    return loudness(finish(.9 * snap + 1.3 * whip + body, .22), -29.5, .32)


def air_jump(seed):
    """Light: a small spark and a puff, no low thump (it is not a hit)."""
    rng = np.random.default_rng(seed)
    n, t = clock(.26)
    snap = 1.0 * crackles(n, t, rng, [.003, .012, .028])
    puff = .7 * band_noise(n, rng, 600, 4200) * np.exp(-t * 16) * (1 - np.exp(-t / .003))
    lift = .25 * np.sin(2 * np.pi * (320 * t + 500 * t * t)) * np.exp(-t * 15)
    return loudness(finish(.8 * snap + 1.3 * puff + lift, .17), -31.0, .24)


# ------------------------------------------------------------------- the reward moment
def electrocute(seed):
    """Crack, a low thud that gives the jolt weight, and a mains-gated buzz tail."""
    rng = np.random.default_rng(seed)
    n, t = clock(.50)
    crack = 1.4 * band_noise(n, rng, 1200, 8000) * np.exp(-t * 60)
    crack += 1.3 * crackles(n, t, rng, [.004, .011, .020, .034, .055, .085, .13, .19]) * np.exp(-t * 8)
    thud = 1.3 * np.sin(2 * np.pi * (95 * t - 60 * t * t)) * np.exp(-t * 11)
    thud += .5 * band_noise(n, rng, 60, 400) * np.exp(-t * 14)
    buzz = .25 * np.sign(np.sin(2 * np.pi * 120 * t)) * band_noise(n, rng, 800, 3500) * np.exp(-t * 9)
    return loudness(finish(crack + thud + 2.0 * buzz, .23), -30.0, .36)


# --------------------------------------------------------------------- original Gaze
GAZE_ROOT = 55.0  # Hz. Every Gaze cue is tuned around this so rise, loop and end read as one voice.


def gaze_rise(seed=7100):
    """Wind-up (default 0.68 s): pitch and crackle density climb into the ignite."""
    rng = np.random.default_rng(seed)
    n, t = clock(.70)
    p = t / .70
    phase = 2 * np.pi * np.cumsum(GAZE_ROOT * 2 * (1 + 2.0 * p ** 2)) / RATE
    hum = np.sin(phase) + .45 * np.sin(2 * phase + .6) + .25 * np.sin(3 * phase + 1.7)
    air = band_noise(n, rng, 700, 6000)
    signal = (.55 * hum + .30 * air * p) * (.08 + .92 * p ** 1.7)
    centers = .70 * (1 - (1 - np.linspace(.05, .98, 22)) ** 2.0)
    signal += .7 * crackles(n, t, rng, centers) * (.2 + .8 * p)
    return finish(signal, .26, attack=.02, release=.012)


def gaze_ignite(seed=7200):
    """The beam opens: hard crack, a falling low boom, and a bright tail that hands off to the loop."""
    rng = np.random.default_rng(seed)
    n, t = clock(.95)
    crack = 1.6 * band_noise(n, rng, 1400, 9000) * np.exp(-t * 55)
    crack += 1.4 * crackles(n, t, rng, [.004, .010, .019, .031, .050, .078, .12, .18, .26]) * np.exp(-t * 6)
    boom = 1.5 * np.sin(2 * np.pi * (GAZE_ROOT * 2.2 * t - 42 * t * t)) * np.exp(-t * 5.5) * (1 - np.exp(-t / .004))
    rumble = .6 * band_noise(n, rng, 35, 220) * np.exp(-t * 6)
    tail = .35 * band_noise(n, rng, 900, 5000) * np.exp(-t * 4.5)
    return finish(crack + boom + rumble + tail, .50, release=.12)


def gaze_beam_loop(seed=7300):
    """Seamless 2 s bed for the 7 s channel: integer-period hum, slow breathing, circular crackle.
    One loop replaces the two vanilla loops (Loader hum + Captain crackle)."""
    rng = np.random.default_rng(seed)
    duration = 2.0
    n, t = clock(duration)
    hum = .50 * np.sin(2 * np.pi * GAZE_ROOT * t) + .34 * np.sin(2 * np.pi * 2 * GAZE_ROOT * t + .4)
    hum += .20 * np.sin(2 * np.pi * 3 * GAZE_ROOT * t + 1.1) + .10 * np.sin(2 * np.pi * 6 * GAZE_ROOT * t + 2.0)
    # Mains-style gating gives the "live current" rasp without a square-wave beep.
    rasp = .22 * band_noise(n, rng, 500, 3200) * (.5 + .5 * np.sin(2 * np.pi * 2 * GAZE_ROOT * t)) ** 2
    air = .10 * band_noise(n, rng, 1500, 7000)
    signal = (hum + rasp + air) * (.86 + .09 * np.cos(2 * np.pi * 1.5 * t) + .05 * np.cos(2 * np.pi * 4 * t + .8))
    crisp = band_noise(n, rng, 1400, 8000)
    for center in rng.uniform(0, duration, 46):
        dist = (t - center + duration / 2) % duration - duration / 2  # wraps the loop point
        signal += .9 * crisp * np.exp(-(dist / rng.uniform(.0009, .0030)) ** 2) * rng.uniform(.3, 1.0)
    signal -= np.mean(signal)
    return signal * (.13 / np.max(np.abs(signal)))


def gaze_end(seed=7400):
    """Power-down: the hum falls away and the last sparks fizzle out."""
    rng = np.random.default_rng(seed)
    n, t = clock(.62)
    p = t / .62
    phase = 2 * np.pi * np.cumsum(GAZE_ROOT * 2 * (1 - .62 * p)) / RATE
    hum = (np.sin(phase) + .4 * np.sin(2 * phase + .5)) * np.exp(-t * 5)
    air = .5 * band_noise(n, rng, 800, 5000) * np.exp(-t * 7)
    sparks = crackles(n, t, rng, .62 * .8 * rng.uniform(0, 1, 12) ** 1.7) * np.exp(-t * 6)
    return finish(.8 * hum + air + .9 * sparks, .22)


def gaze_fork_hit(seed):
    """The beam's side arcs: a small dry zap, quieter and shorter than a chain hop."""
    rng = np.random.default_rng(seed)
    n, t = clock(.16)
    zap = 1.2 * crackles(n, t, rng, [.003, .010, .022, .040])
    tick = .4 * np.sin(2 * np.pi * (900 * t - 1800 * t * t)) * np.exp(-t * 40)
    return finish(zap + tick + .2 * band_noise(n, rng, 900, 5000) * np.exp(-t * 30), .12, release=.03)


# ------------------------------------------------------------------------ alternates
def alternates():
    """Two extra takes of each cue the player hears several times a second. Take A stays the
    shipped media (byte-identical), so nothing already validated changes. The takes reuse the
    shipped recipe with new seeds, then shift pitch a few cents."""
    made = {}
    index_of = {name: i for i, name in enumerate(ROLES)}
    plan = {  # name: ((seed offset, cents), ...)
        "ArcBoltCast": ((100, -55), (200, 60)), "ChainHop": ((100, 70), (200, -65)),
        "StaticTier": ((100, 90), (200, -80)), "CircuitPulse": ((100, -45), (200, 50)),
        "Footstep": ((100, -60), (200, 55)), "FootstepRun": ((100, 50), (200, -55)),
    }
    for name, takes in plan.items():
        duration, peak, kind = ROLES[name]
        original = read_source(name)
        original_rms = 20 * math.log10(math.sqrt(np.mean(original ** 2)))
        original_peak = np.max(np.abs(original))
        for letter, (offset, cents) in zip("BC", takes):
            # Offsets keep (index % 5), so the role's chirp frequency matches take A.
            pcm = synth(name, duration, peak, kind, index_of[name] + offset).astype(float) / 32768
            take = repitch(pcm, cents)
            # Same loudness as take A (new seeds move the crackles, which moves the RMS).
            take = loudness(finish(take, original_peak, attack=.001, release=.02), original_rms, original_peak * 1.3)
            made[name + letter] = take
    # BoltImpact is ChainHop at 0.82 gain (quiet_arc_impact.py); its alternates follow the same rule.
    for letter in "BC":
        made["BoltImpact" + letter] = made["ChainHop" + letter] * .82
    return made


# ------------------------------------------------------------------------------ output
def measure(signal):
    env = np.abs(signal)
    peak = env.max()
    spectrum = np.abs(np.fft.rfft(signal)) ** 2
    freqs = np.fft.rfftfreq(len(signal), 1 / RATE)
    total = spectrum.sum() + 1e-20
    return {
        "seconds": round(len(signal) / RATE, 3),
        "peak_dbfs": round(20 * math.log10(peak), 2),
        "rms_dbfs": round(20 * math.log10(math.sqrt(np.mean(signal ** 2))), 2),
        # Time from 10% to 90% of peak: how long the cue takes to "arrive".
        "attack_ms": round((np.argmax(env >= .9 * peak) - np.argmax(env >= .1 * peak)) / RATE * 1000, 1),
        "below_200hz_pct": round(100 * spectrum[freqs < 200].sum() / total, 1),
        "centroid_hz": round(float((spectrum * freqs).sum() / total)),
    }


def write(path, signal):
    pcm = np.round(np.clip(signal, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(RATE)
        stream.writeframes(pcm.tobytes())
    return pcm


def build():
    cues = {}
    for letter, seed in zip("ABC", (11, 12, 13)):
        cues["ArcStepStart" + letter] = arc_step_start(seed)
        cues["SpearThrow" + letter] = spear_throw(seed + 20)
        cues["Electrocute" + letter] = electrocute(seed + 40)
    for letter, seed in zip("AB", (71, 72)):
        cues["AirJump" + letter] = air_jump(seed)
        cues["GazeForkHit" + letter] = gaze_fork_hit(seed + 20)
    cues["GazeRise"] = gaze_rise()
    cues["GazeIgnite"] = gaze_ignite()
    cues["GazeBeamLoop"] = gaze_beam_loop()
    cues["GazeEnd"] = gaze_end()
    cues.update(alternates())
    return cues


def silence(seconds):
    return np.zeros(round(seconds * RATE))


def place(track, signal, at):
    start = round(at * RATE)
    track[start:start + len(signal)] += signal[:max(0, len(track) - start)]


def auditions(cues):
    """Two listening files. Compare: each cue as shipped (twice), then the proposal.
    In context: the cues at their real in-game timings (from the 1.3 showcase timeline)."""
    marks, parts, at = [], [], 0.0

    def add(label, signal, gap=.45):
        nonlocal at
        marks.append({"seconds": round(at, 2), "cue": label})
        parts.extend([signal, silence(gap)])
        at += len(signal) / RATE + gap

    for name, takes in (("ArcStepStart", "ABC"), ("SpearThrow", "ABC"), ("AirJump", "AB"), ("Electrocute", "ABC")):
        shipped = read_source(name)
        add(name + " shipped", shipped)
        add(name + " shipped", shipped, gap=.9)
        for letter in takes:
            add(name + " proposed " + letter, cues[name + letter])
        parts.append(silence(.8))
        at += .8
    compare = np.concatenate(parts)

    rng = np.random.default_rng(1)
    track = np.zeros(round(31 * RATE))
    context = []

    def run(label, start, names, spacing, count, pick):
        context.append({"seconds": start, "cue": label})
        last = None
        for i in range(count):
            choice = pick(names, last)
            last = choice
            place(track, choice, start + i * spacing)

    def same(names, last):
        return names[0]

    def shuffled(names, last):  # never the same take twice in a row
        options = [x for x in names if x is not last]
        return options[rng.integers(len(options))]

    bolt = [read_source("ArcBoltCast")] + [cues["ArcBoltCast" + l] for l in "BC"]
    step = [read_source("FootstepRun")] + [cues["FootstepRun" + l] for l in "BC"]
    tick = [read_source("StaticTier")] + [cues["StaticTier" + l] for l in "BC"]
    run("Arc Bolt x8, shipped (one sample)", 0.0, bolt, .5, 8, same)
    run("Arc Bolt x8, three takes", 4.5, bolt, .5, 8, shuffled)
    run("Run footsteps x10, shipped", 9.0, step, .33, 10, same)
    run("Run footsteps x10, three takes", 12.8, step, .33, 10, shuffled)
    run("Static tick x8, shipped", 16.6, tick, .3, 8, same)
    run("Static tick x8, three takes", 19.4, tick, .3, 8, shuffled)

    # Gaze at real timings: rise 0.68 s, ignite, 6 s of beam with side arcs, end.
    start = 22.4
    context.append({"seconds": start, "cue": "Gaze: rise, ignite, beam loop with fork hits, end"})
    place(track, cues["GazeRise"], start)
    ignite = start + .68
    place(track, cues["GazeIgnite"], ignite)
    loop = np.tile(cues["GazeBeamLoop"], 3)[:round(6.0 * RATE)].copy()
    ramp = np.arange(len(loop)) / RATE
    loop *= np.minimum(1, ramp / .25) * np.clip((6.0 - ramp) / .12, 0, 1)  # in under the ignite, 120 ms stop
    place(track, loop, ignite + .05)
    for i, offset in enumerate((1.0, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)):
        place(track, cues["GazeForkHit" + "AB"[i % 2]], ignite + offset)
    place(track, cues["GazeEnd"], ignite + 6.0)
    return compare, marks, track, context


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cues = build()
    manifest = []
    for name, signal in cues.items():
        pcm = write(OUT / (name + ".wav"), signal)
        loop = name.endswith("Loop")
        if loop:
            assert abs(int(pcm[0]) - int(pcm[-1])) / 32768 < .012, name + " loop seam"
        else:
            assert pcm[0] == 0 and pcm[-1] == 0, name + " endpoint click"
        assert np.max(np.abs(signal)) <= .51, name + " exceeded headroom"
        manifest.append(dict({"name": name, "loop": loop}, **measure(signal)))
    shipped = [dict({"name": name}, **measure(read_source(name)))
               for name in ("ArcStepStart", "SpearThrow", "AirJump", "Electrocute")]
    compare, marks, context, context_marks = auditions(cues)
    write(OUT / "audition-compare.wav", compare)
    write(OUT / "audition-in-context.wav", context)
    (OUT / "manifest.json").write_text(json.dumps(
        {"candidates": manifest, "shipped_for_comparison": shipped,
         "audition_compare": marks, "audition_in_context": context_marks}, indent=2) + "\n", encoding="utf-8")
    print(f"FEEL_PASS_CANDIDATES: {len(manifest)} cues, endpoints/loop seam/headroom verified; "
          "art/audio/source and the bank are untouched.")


if __name__ == "__main__":
    main()
