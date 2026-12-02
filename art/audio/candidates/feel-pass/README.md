# Feel pass candidates (not in the bank)

Produced by `python tools/audio/feel_pass.py` from the November 2026 feel review.
These are **listening candidates**. `art/audio/source`, the Wwise project and the
shipped `HollowSaint.bnk` are unchanged, and no runtime code references these cues yet.
The WAVs are not committed (they regenerate byte-for-byte from the script, and it keeps
them out of LFS). Nobody has listened to them: they were shaped from measurements only. Levels are
source levels; the in-game mix is still a Wwise trim decided by ear.

## Listen first

- `audition-compare.wav`: each reworked cue as shipped (twice), then the proposed takes.
- `audition-in-context.wav`: eight Arc Bolts, ten run footsteps and eight Static ticks,
  first as shipped (one sample repeated) and then with three takes shuffled; then a full
  Gaze at its real timings (0.68 s rise, ignite, 6 s beam with side arcs, end).
- `manifest.json` has the timestamps for both files and the measurements below.

## What changed and why

| Cue | Shipped | Candidate |
|---|---|---|
| ArcStepStart, SpearThrow, AirJump | A symmetric swell that peaks about 120 ms after the input | Snap in the first few ms, air trailing off after it. Three takes (two for AirJump) |
| Electrocute | Same recipe as a dozen other cues, 3.5% of its energy below 200 Hz | Crack, low thud and a mains-gated buzz: 42% to 48% below 200 Hz. Three takes |
| ArcBoltCast, ChainHop, BoltImpact, StaticTier, CircuitPulse, Footstep, FootstepRun | One sample each, no pitch or volume variation | Takes B and C from the shipped recipe with new seeds and a 45 to 90 cent shift, matched to take A's loudness. Take A stays the shipped media |
| GazeRise, GazeIgnite, GazeBeamLoop, GazeEnd, GazeForkHit | Railgunner, Captain, Artificer and Loader events | Original cues tuned around one 55 Hz root so the rise, loop and end read as one voice |

## Promoting them (after listening)

1. Copy the accepted WAVs into `art/audio/source` under their event names. Reworked
   cues replace the shipped file (`ArcStepStartA.wav` becomes `ArcStepStart.wav`);
   additional takes keep a suffix (`ArcStepStart2.wav`), and the Gaze cues are new names.
   `author_bank.py` already creates a sound and `Play_HS_<name>` event for every source
   WAV, and a `Stop_HS_` event for any name ending in `Loop`.
2. Rebuild with Wwise 2023.1.4 (`author_bank.py`, then `check_bank.py`), record a
   preservation check against the 1.3.2 bank like `orb-dash-validation.json`.
3. Runtime, in the same change as the new bank: `KitSfx` picks a take at random
   without repeating the last one; `GazeSfx` uses the new events when the custom bank
   is ready and keeps today's vanilla events as the fallback; `GazeBeamFx.StopHum`
   stops `GazeBeamLoop` on the same emitter that started it.
4. Mix in game with `tools/audio/Run-AudioCapture.ps1`, then set `MIX_TRIM_DB`.
