"""Animation refinement pass 16: clip edits made on the baked Unity clips.

Reads the shipping 24 fps clips in GameFoundation10r1/Clips (Git LFS; fetch them with
`git lfs pull --include="HollowSaintUnityProject/Assets/HollowSaint/GameFoundation10r1/Clips/*.anim"`),
computes the edits below and writes only the changed keys to
HollowSaintUnityProject/Assets/HollowSaint/Source/refine16/clip-deltas.json.
FoundationBundleBuilder16 applies that file to copies of the clips, so no .anim is rewritten
here and nothing new goes into LFS. Deterministic; needs numpy only.

  python tools/anim/refine16.py            write the deltas and the validation report
  python tools/anim/refine16.py --check    recompute and fail if the committed files differ

Edits (character space: x right, y up, z forward, metres):
  Idle combat fidget   body was identical to Idle combat (only the right wrist and fingers moved).
                       Adds a torso twist and resettle with a head tilt. Feet, pelvis and arms keep
                       their local keys, so the stance stays planted.
  Idle fidget 2        body was the same as Idle fidget 1 apart from wrists and forearms. Adds a
                       neck roll with a small chest lift.
  Arc Step left/right end
                       the left foot crossed 58-61 cm in one frame (frame 2 to 3) after two slow
                       frames. Frames 1 and 2 are retimed (whole pose, sampled from the original
                       motion) so the swing accelerates like the forward landing does.
First and last frames are never changed, so every seam and hand-off is as before.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CLIPS = ROOT / 'HollowSaintUnityProject/Assets/HollowSaint/GameFoundation10r1/Clips'
OUT = ROOT / 'HollowSaintUnityProject/Assets/HollowSaint/Source/refine16/clip-deltas.json'
REPORT = ROOT / 'docs/dev/anim-refine16-validation.json'
RIG = 'Hollow Saint | v8 rig/root/pelvis'
SPINE, CHEST = RIG + '/spine', RIG + '/spine/chest'
NECK, HEAD = CHEST + '/neck', CHEST + '/neck/head'

NUM = r'(-?[\d.eE+-]+)'
RQ = re.compile(r'time: ' + NUM + r'\n\s+value: \{x: ' + NUM + ', y: ' + NUM + ', z: ' + NUM + ', w: ' + NUM + r'\}')
RP = re.compile(r'time: ' + NUM + r'\n\s+value: \{x: ' + NUM + ', y: ' + NUM + ', z: ' + NUM + r'\}')


def load(name):
    path = CLIPS / (name + '.anim')
    text = path.read_text()
    if text.startswith('version https://git-lfs'):
        sys.exit(f'{path.name} is an LFS pointer; run the git lfs pull in the docstring first')
    cut = {k: text.index('  ' + k + ':') for k in ('m_RotationCurves', 'm_CompressedRotationCurves', 'm_PositionCurves', 'm_ScaleCurves')}
    clip = {'name': name, 'rot': {}, 'pos': {}}
    for key, chunk, rx in (('rot', text[cut['m_RotationCurves']:cut['m_CompressedRotationCurves']], RQ),
                           ('pos', text[cut['m_PositionCurves']:cut['m_ScaleCurves']], RP)):
        for part in chunk.split('\n  - curve:')[1:]:
            # Unity folds long paths onto continuation lines (deeper indent); join them with a space.
            m = re.search(r'\n    path: (.*(?:\n      +\S.*)*)', part)
            bone = ' '.join(line.strip() for line in m.group(1).split('\n')).strip("'") if m else ''
            a = np.array(rx.findall(part), dtype=float)
            if len(a):
                assert bone not in clip[key], f'{name}: two {key} curves read as {bone!r}'
                clip[key][bone] = a[:, 1:]
                clip.setdefault('times', a[:, 0])
    clip['frames'] = len(clip['times'])
    clip['rate'] = float(re.search(r'm_SampleRate: (\S+)', text).group(1))
    assert all(len(v) == clip['frames'] for k in ('rot', 'pos') for v in clip[k].values()), name
    assert np.allclose(clip['times'], np.arange(clip['frames']) / clip['rate'], atol=1e-4), name
    return clip


# ---------------------------------------------------------------- quaternions (x, y, z, w)
def qmul(a, b):
    ax, ay, az, aw = a.T
    bx, by, bz, bw = b.T
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], 1)


def qconj(q):
    return q * np.array([-1.0, -1.0, -1.0, 1.0])


def qrot(q, v):
    u, w = q[:, :3], q[:, 3:4]
    return v + 2 * np.cross(u, np.cross(u, v) + w * v)


def qnorm(q):
    return q / np.linalg.norm(q, axis=1, keepdims=True)


def axis_angle(axis, degrees):
    """Per-frame rotation about a fixed character-space axis."""
    half = np.radians(np.asarray(degrees, dtype=float)) / 2
    return np.concatenate([np.outer(np.sin(half), axis), np.cos(half)[:, None]], 1)


def slerp(a, b, t):
    d = float(np.dot(a, b))
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        q = a + t * (b - a)
    else:
        th = np.arccos(d)
        q = (np.sin((1 - t) * th) * a + np.sin(t * th) * b) / np.sin(th)
    return q / np.linalg.norm(q)


def world(clip):
    """World rotation and position of every animated transform, per frame."""
    out = {}
    for path in sorted(clip['rot'], key=lambda s: s.count('/')):
        q = qnorm(clip['rot'][path])
        t = clip['pos'].get(path, np.zeros((clip['frames'], 3)))
        parent = path.rsplit('/', 1)[0] if '/' in path else None
        if parent in out:
            pq, pt = out[parent]
            out[path] = (qmul(pq, q), pt + qrot(pq, t))
        else:
            out[path] = (q, t)
    return out


# ---------------------------------------------------------------- edits
def bump(frames, start, peak, release, end):
    """0 before start, eased to 1 at peak, held to release, eased to 0 at end."""
    f = np.arange(frames, dtype=float)
    ease = lambda x: x * x * x * (x * (6 * x - 15) + 10)
    up = ease(np.clip((f - start) / max(peak - start, 1e-9), 0, 1))
    down = ease(np.clip((end - f) / max(end - release, 1e-9), 0, 1))
    return np.minimum(up, down)


def turn(clip, base_world, bone, axis, degrees):
    """Rotate a bone (and so everything under it) about a character-space axis on top of its
    authored motion. The axis rides along with any turn already added to the bone's parents."""
    parent = bone.rsplit('/', 1)[0]
    pw = base_world[parent][0]
    delta = qmul(qmul(qconj(pw), axis_angle(axis, degrees)), pw)
    clip['rot'][bone] = qnorm(qmul(delta, clip['rot'][bone]))


X, Y, Z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)   # pitch forward, yaw right, tilt left


def combat_fidget(clip):
    n, w = clip['frames'], world(clip)
    twist = 1.0 * bump(n, 5, 14, 17, 29) - 0.4 * bump(n, 25, 33, 35, 45)   # wind right, settle past centre
    lift = bump(n, 4, 13, 18, 32)
    turn(clip, w, SPINE, Y, 3.0 * twist)
    turn(clip, w, CHEST, Y, 5.0 * twist)
    turn(clip, w, CHEST, X, -3.0 * lift)
    turn(clip, w, CHEST, Z, 2.0 * twist)
    turn(clip, w, NECK, Y, -3.0 * twist)                                    # eyes stay near the target
    turn(clip, w, HEAD, Y, -2.0 * twist)
    turn(clip, w, HEAD, Z, 6.0 * bump(n, 10, 19, 23, 37))


def neck_roll(clip):
    n, w = clip['frames'], world(clip)
    side = bump(n, 8, 18, 21, 31) - bump(n, 30, 40, 43, 53)                 # tilt one way, roll through, the other
    back = bump(n, 18, 30, 31, 43)
    lift = bump(n, 14, 29, 33, 50)
    turn(clip, w, SPINE, X, -1.5 * lift)
    turn(clip, w, CHEST, X, -3.0 * lift)
    turn(clip, w, NECK, Z, 4.0 * side)
    turn(clip, w, HEAD, Z, 6.0 * side)
    turn(clip, w, NECK, X, -2.0 * back)
    turn(clip, w, HEAD, X, -4.0 * back)
    turn(clip, w, HEAD, Y, -3.0 * side)


def sample(clip, t):
    """Whole pose at fractional frame t of the original motion."""
    i = min(int(np.floor(t)), clip['frames'] - 2)
    u = t - i
    rot = {b: slerp(v[i] / np.linalg.norm(v[i]), v[i + 1] / np.linalg.norm(v[i + 1]), u) for b, v in clip['rot'].items()}
    pos = {b: v[i] * (1 - u) + v[i + 1] * u for b, v in clip['pos'].items()}
    return rot, pos


LANDING_FOOT = RIG + '/L thigh/L shin/L foot'


def retime_landing(clip):
    """Frames 1 and 2 take poses from later in the original swing so the foot's per-frame travel
    over frames 0-3 follows the forward landing's shape (rising, then the short contact step)."""
    src = {'rot': {b: v.copy() for b, v in clip['rot'].items()}, 'pos': {b: v.copy() for b, v in clip['pos'].items()},
           'frames': clip['frames']}
    target = np.array([0.24, 0.33, 0.43])                                   # Arc_Step_end frames 0-3: 17/23/31 %
    best = None
    for t1 in np.arange(1.0, 2.96, 0.02):
        for t2 in np.arange(t1 + 0.1, 2.99, 0.02):
            trial = {'rot': {b: v.copy() for b, v in src['rot'].items()}, 'pos': {b: v.copy() for b, v in src['pos'].items()},
                     'frames': 4}
            for frame, t in ((1, t1), (2, t2)):
                rot, pos = sample(src, t)
                for b in rot:
                    trial['rot'][b][frame] = rot[b]
                for b in pos:
                    trial['pos'][b][frame] = pos[b]
            for k in ('rot', 'pos'):
                trial[k] = {b: v[:4] for b, v in trial[k].items()}
            foot = world(trial)[LANDING_FOOT][1]
            step = np.linalg.norm(np.diff(foot, axis=0), axis=1)
            cost = float(np.sum((step / step.sum() - target) ** 2))
            if best is None or cost < best[0] - 1e-12:
                best = (cost, round(float(t1), 2), round(float(t2), 2))
    for frame, t in ((1, best[1]), (2, best[2])):
        rot, pos = sample(src, t)
        for b in rot:
            clip['rot'][b][frame] = rot[b]
        for b in pos:
            clip['pos'][b][frame] = pos[b]
    return {'frame1_from': best[1], 'frame2_from': best[2]}


EDITS = [('Idle_combat_fidget', combat_fidget), ('Idle_fidget_2', neck_roll),
         ('Arc_Step_left_end', retime_landing), ('Arc_Step_right_end', retime_landing)]
WATCH = {'head': HEAD + '/head socket', 'chest': CHEST, 'L hand': CHEST + '/L upperarm/L forearm/L hand',
         'R hand': CHEST + '/R upperarm/R forearm/R hand', 'L foot': LANDING_FOOT, 'R foot': RIG + '/R thigh/R shin/R foot',
         'halo': CHEST + '/halo root'}


def measure(clip):
    w = world(clip)
    out = {}
    for label, bone in WATCH.items():
        p = w[bone][1]
        step = np.linalg.norm(np.diff(p, axis=0), axis=1) * 100
        out[label] = {'range_cm': round(float(np.ptp(p, axis=0).max() * 100), 2),
                      'max_step_cm': round(float(step.max()), 2), 'max_step_frame': int(step.argmax()) + 1,
                      'first_steps_cm': [round(float(s), 1) for s in step[:5]]}
    return out


def build():
    doc, report = {'source': 'GameFoundation10r1/Clips', 'clips': []}, {}
    for name, edit in EDITS:
        clip = load(name)
        before = {k: {b: v.copy() for b, v in clip[k].items()} for k in ('rot', 'pos')}
        was = measure(clip)
        note = edit(clip) or {}
        tracks, changed_frames = [], set()
        for kind in ('rot', 'pos'):
            for bone in sorted(clip[kind]):
                new, old = clip[kind][bone], before[kind][bone]
                if kind == 'rot':                                            # stay on the authored hemisphere
                    flip = np.sum(new * old, axis=1) < 0
                    new[flip] *= -1
                frames = [int(i) for i in np.nonzero(np.abs(new - old).max(axis=1) > 1e-7)[0]]
                if not frames:
                    continue
                changed_frames.update(frames)
                tracks.append({'path': bone, 'kind': kind, 'frames': frames,
                               'values': [round(float(x), 7) for i in frames for x in new[i]]})
        assert 0 not in changed_frames and clip['frames'] - 1 not in changed_frames, name + ': an end frame moved'
        doc['clips'].append({'clip': name, 'frameCount': clip['frames'], 'sampleRate': clip['rate'], 'tracks': tracks})
        report[name] = {'frames': clip['frames'], 'changed_tracks': len(tracks),
                        'changed_frame_range': [min(changed_frames), max(changed_frames)], **note,
                        'before': was, 'after': measure(clip)}
    return json.dumps(doc, separators=(',', ':')) + '\n', json.dumps(report, indent=1) + '\n'


if __name__ == '__main__':
    deltas, report = build()
    if '--check' in sys.argv:
        ok = OUT.read_text() == deltas and REPORT.read_text() == report
        print('refine16: committed deltas ' + ('match' if ok else 'DIFFER'))
        sys.exit(0 if ok else 1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(deltas)
    REPORT.write_text(report)
    print(report)
    print('wrote', OUT.relative_to(ROOT), len(deltas), 'bytes')
