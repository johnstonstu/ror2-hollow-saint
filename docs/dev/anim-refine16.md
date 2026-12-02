# Animation refinement pass 16 (after 1.3.2)

Candidate only: nothing here ships until Stu has played it. `Make-Package.ps1`, `doctor.ps1` and
`asset-inputs.json` still pin bundle15.

## What changed

Four clips, edited on the baked 24 fps Unity clips (no Blender round trip):

| Clip | Before | After |
|---|---|---|
| Idle combat fidget | Body identical to Idle combat; only the right wrist and fingers moved | Torso winds right and settles back past centre, chest lifts, head tilts. Feet, pelvis and arm keys untouched |
| Idle fidget 2 | Same body as Idle fidget 1; wrists and forearms differed | Neck roll (tilt, roll back through, tilt the other way) with a small chest lift |
| Arc Step left end, right end | Left foot crossed 58 / 61 cm in one frame after two slow frames | Frames 1 and 2 retimed from the original motion: 21 / 28 / 37 cm and 23 / 31 / 40 cm, the forward landing's shape |

First and last frames are unchanged in every clip, so seams and hand-offs are as before. The new
head positions stay inside the range the shipped idle and locomotion clips already use relative
to the chest (the halo hangs off the chest), so no new halo clearance case is introduced. That
is a measurement, not a render: nobody has looked at these yet.

Measured and left alone: strafe runs and walks plant at a constant speed and `Run right` is the
mirror of `Run left`; the backward dash start and the Jump arm throw are fast but are launches.

## How it is built

1. `python tools/anim/refine16.py` reads `GameFoundation10r1/Clips` and writes only the changed
   keys to `Assets/HollowSaint/Source/refine16/clip-deltas.json` plus
   `docs/dev/anim-refine16-validation.json`. `--check` proves the committed files regenerate.
2. `FoundationBundleBuilder16.RunBatch` (Unity 2021.3.33f1, batch mode, no `-quit`) copies the four
   clips into `GameFoundation16/`, applies the keys, checks every other curve is retained, binds
   the copies through the override controller next to the two spear clips, and builds
   `artifacts/foundation/bundle16/hollowsaintassets` with bundle15's atlases.

To try it in game, stage with the bundle override as a separate, opt-in step. To ship it, repin
the three files above to bundle16's hash after the playtest.
