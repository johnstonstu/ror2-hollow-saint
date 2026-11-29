# Hollow Saint audio

Mostly original deterministic synthesis, mono PCM16 at 48 kHz. Soft filtered
footfalls, airy glide, restrained electrical Circuit and attack accents are
starting levels for gameplay mixing.

## Variation pass (after 1.3.2)

Every cue used to be a single sample with no pitch or volume variation. `tools/audio/sound_takes.py`
adds takes 2 and 3 for the 22 one-shots that repeat (Arc Bolt cast and impact, chain hop, Static
tick, charge tick, Electrocute, Circuit pulse, footsteps, landing, air jump, Arc Step, spear
throw/impact/struck/pulse/catch/burst, thunder release and strike). Take 1 is the shipped media and
event, unchanged. Takes reuse the cue's own recipe with a new seed, or the shipped audio where it
no longer matches a recipe, shifted 40 to 90 cents and matched to take 1's length and loudness.
`KitSfx.Take` picks a take at random and never repeats the previous one; vanilla fallbacks are
untouched. Gaze load and surge cues keep one take because their pitch is the charge readout.
The charged spear release and Orb throw are not varied yet (their lifecycle checks pin event names).

```powershell
python tools/audio/sound_takes.py prepare <1.3.2-bank-copy>   # already applied to the checked-in project
WwiseConsole.exe generate-soundbank <absolute .wproj> --platform Windows --bank HollowSaint --save --no-source-control --header-file
python tools/audio/sound_takes.py check <1.3.2-bank-copy>
python tools/audio/check_bank.py
```

`sound-takes-validation.json` records that all earlier media and routing objects are byte-identical.
`candidates/takes/takes-listening.wav` (generated, not committed) plays each cue eight times as one
sample and then eight times with the takes shuffled. `candidates/feel-pass/` holds unshipped ideas
from the same review (front-loaded dash/throw cues, a heavier Electrocute, original Gaze beam sounds).
Audio files are plain git files, not LFS (see `.gitattributes`).

## 1.3.2 Orb and dash follow-up

The current bank adds four isolated original cues: `OrbChargeStart` (0.55 s
electrical rise), `OrbChargeLoop` (2 s repeating low buzz/sparse crackle),
`OrbThrow` (0.48 s discharge and short low tail), and `ArcStepCrackle` (0.22 s
quiet dash accent). The recipe combines original ChainHop, ThunderRelease and
SpearThrow sources with deterministic synthesis. No new third-party audio.

The Orb start/throw peak at -9 dBFS, hold at -17 dBFS and dash accent at
-23 dBFS before the existing SFX bus/positional attenuation. These are source
levels, not perceived loudness claims. The original dash sound is retained.
The held loop starts once after 0.20 s and stops by exact playing ID over 70 ms
on release or 180 ms on cancel. A separate, stationary two-second throw emitter
preserves its finite tail when the first flight effect immediately hits.

`tools/audio/orb_dash_audio.py` records the additive recipe and checks against
the pinned pre-change bank (`06F01337...C88117`). Its `prepare` operation is for
adding the four objects to that baseline once. The checked-in project/sources
can be rebuilt directly with WwiseConsole; pass an **absolute project path**.
Then run `python tools/audio/check_bank.py`. The delta `check` accepts the
saved baseline bank and the preview output directory as its final arguments.

`orb-dash-validation.json` proves all 50 previous media entries and all 161
previous routing objects are byte-identical, with four media entries and five
events added. The general checker now covers all 54 sources/60 events,
including the earlier Gaze cues, and reads loop properties alongside mix trims.
No Init bank is shipped. The dry preview and preservation baseline for this
session are under `artifacts/audio/orb-dash-132-20261010T175026Z/`.
Native listening in combat remains required to set the final mix.

## Earlier audio work

**v0.9.1: three cues come from recorded samples** (Pixabay Content License, see
`samples/CREDITS.md`): `ThunderStrike` (replaces the synthesized thunderclap),
and the new `SpearBurst` (charged Stormspear impact, burst radius 5 m and up; taps
keep the synthesized `SpearImpact`) and `SpearThrowHeavy` (layer on charged and
crown throws). `tools/audio/import_samples.py` trims, fades, filters and levels them.

`hollow-saint-audition.wav` plays footsteps, glide, Circuit, cast and chain with
half-second gaps, followed by Answered Prayer at its actual timings (charge at
0, launch at 0.35, impact at 0.60 seconds). `audition-cues.json` gives timestamps. `source/manifest.json`
records individual peak/RMS levels. `bank-validation.json` records binary checks
and zero clipped samples. Listening in combat and testing the game's SFX slider
remain required; offline amplitude does not establish perceived in-game balance.

Use Python with numpy, then Wwise 2023.1.4.8496 at the path in the authoring script:

```powershell
python tools/audio/synthesize_sfx.py
python tools/audio/import_samples.py   # must follow synthesize: replaces ThunderStrike
python tools/audio/quiet_arc_impact.py # dedicated BoltImpact: ChainHop crackle at 0.82 source gain
python tools/audio/author_bank.py
python tools/audio/check_bank.py
```

The checked-in Wwise project already contains the sound/event objects. Authoring
copies source WAVs into Originals, refreshes properties and events, and generates
`HollowSaintAudio/GeneratedSoundBanks/Windows/HollowSaint.bnk` (format 150).
Only that content bank is embedded. Never ship or load generated `Init.bnk`;
the content references the game's existing SFX_BUS 213475909 and defines no bus.

Private solo feedback: main Arc Bolt impact now uses `Play_HS_BoltImpact` with
a copy of the established ChainHop electrical crackle at 0.82 PCM gain (about
-1.72 dB), padded to its historical media duration. ChainHop itself is unchanged.
The added Gaze pulse cue uses the existing 0.24-second `Play_HS_ThunderRelease`
discharge, with the indexed `Play_captain_m2_tazer_shoot` fallback. Clustered
launch acknowledgements coalesce for 0.24 seconds; original Gaze startup, loops
and end events are unchanged. Native perceived mix still requires playtesting.

For this narrow delta, missing sampled authoring WAVs were recovered from the
installed bank. Headless Wwise reprocessed one unrelated SpearBurst source;
`preserve_feedback_media.py <baseline-bank>` restores its original media slot.
`check_feedback_audio.py <baseline-bank>` verifies all 34 unrelated media entries
and the event hierarchy are byte-identical, and checks the embedded impact gain.
Normal DLL builds embed the checked-in verified bank without audio authoring.

All 40 sounds use positional spatialization with attenuation: 0 dB through 5 m,
-9 dB at 12 m, -24 dB at 24 m, -60 dB at 40 m. GlideLoop and CircuitLoop are infinite
two-second sources. Their Stop events target only the posting GameObject and
fade over 120 ms. Post start and stop on the same emitter. Event names are listed
in `events.json`.

Answered Prayer uses `Play_HS_ThunderTelegraph` (0.35 s rising static),
`Play_HS_ThunderRelease` (0.24 s discharge), and `Play_HS_ThunderStrike`
(1.2 s thunderclap: sharp crack transient, rolling low rumble tail, peak -11 dBFS like SpearImpact). Runtime uses the strike sound with an owned
copy of the Capacitor visual; the global vanilla effect stays unchanged.
`Stop_HS_ThunderTelegraph` stops only that emitter with a 30 ms fade on cancel,
re-pick, death, or release. For configured gathers longer than the default
0.35 s, the finite static finishes early. Shorter gathers stop it at release.
ArcBoltCast, ChainHop, and ChargeTick have clearer sparse crackles at their
original peak ceilings. Footsteps, glide, and Circuit WAVs are unchanged.

v08 additions: SpearRecall, SpearCatch, FanStart, FanEnd, SpearPulse (quiet, repeats), SpearStruck, and FanLoop (infinite 2 s loop with Stop_HS_FanLoop, same 120 ms emitter-local stop as the other loops). `hollow-saint-audition-v08.wav` (cues in `audition-cues-v08.json`) plays them plus the new ThunderStrike with half-second gaps.

Channel follow-up adds GazeSurge1-5: finite 0.24-second discharge copies at
1.0/1.15/1.30/1.45/1.60 source gain, with no new loops or master gain. Run
`gaze_surges.py prepare <installed-80FE-bank>`, then `author_bank.py`, then
`gaze_surges.py check <installed-80FE-bank>` and `check_bank.py`. The check
preserves all 35 installed WEMs and all 114 old routing objects exactly, and
verifies the five embedded monotonic unclipped levels. Historical feedback
checks above compare the earlier F244 baseline and describe that earlier pass.
