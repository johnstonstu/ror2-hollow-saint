"""Variation pass: two extra takes of every repeated one-shot; nothing shipped changes.

Before this pass each cue was one sample with no pitch or volume variation, so Arc Bolt,
chain hops, Static ticks, footsteps and cloud strikes repeated identically. Take 1 stays
the shipped media and event (byte-identical). Takes 2 and 3 are new events
`Play_HS_<Cue>2` / `Play_HS_<Cue>3` that KitSfx rotates through at random.

  prepare <baseline-bank>   write take WAVs, add sounds/events to the Wwise project
  (WwiseConsole generate-soundbank ... --bank HollowSaint)
  check <baseline-bank>     prove every earlier media entry and routing object is unchanged

Takes come from the cue's own material only: the shipped synth recipe with a new seed where
the shipped file still equals that recipe, otherwise the shipped audio itself, then a pitch
shift of 40 to 90 cents. Each take keeps take 1's length and loudness. No new third-party
audio (ThunderStrike and SpearBurst takes are repitched from the bank's
existing Pixabay-licensed media, see samples/CREDITS.md).
"""
from pathlib import Path
import copy
import hashlib
import json
import math
import sys
import uuid
import wave
import xml.etree.ElementTree as ET
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from author_bank import guid, save  # noqa: E402
from gaze_surges import chunks, media, hierarchy  # noqa: E402
from synthesize_sfx import ROLES as SYNTH_ROLES, synth  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "art/audio/HollowSaintAudio"
SOURCE = ROOT / "art/audio/source"
BANK = PROJECT / "GeneratedSoundBanks/Windows/HollowSaint.bnk"
BASE_SHA = "6281E59F1FC6"  # prefix of the released 1.3.2 bank; the full digest is recorded by check
RATE = 48000

# Cue: cents for takes 2 and 3. Signs alternate so neighbours in a burst do not all drift one way.
# Left alone on purpose: GazeLoad1-5 and GazeSurge1-5 (their pitch IS the charge readout), loops,
# and one-per-cast cues (Circuit open/close/unfold, glide enter/exit, Orb charge start).
TAKES = {
    "ArcBoltCast": (-55, 60), "ChainHop": (70, -65), "BoltImpact": (70, -65), "StaticTier": (90, -80),
    "ChargeTick": (60, -70), "Electrocute": (-50, 55), "CircuitPulse": (-45, 50),
    "Footstep": (-60, 55), "FootstepRun": (50, -55), "Land": (-50, 45), "AirJump": (55, -60),
    "ArcStepStart": (-45, 50), "ArcStepEnd": (50, -45), "ArcStepCrackle": (70, -60),
    "SpearThrow": (-40, 45), "SpearImpact": (-45, 40), "SpearStruck": (60, -55), "SpearPulse": (70, -65),
    "SpearCatch": (-50, 50), "ThunderRelease": (-55, 60),
    "ThunderStrike": (-60, 50), "SpearBurst": (-45, 45),
}
# Not yet: the charged spear release (SpearThrowHeavy) and OrbThrow are posted by StormspearAudio and
# OrbChargeAudio, whose lifecycle checks pin the exact event names. They play once per cooldown.
FROM_BANK = ("ThunderStrike", "SpearBurst")  # sampled cues with no WAV in the repo


def take_names():
    return [name + str(k) for name in TAKES for k in (2, 3)]


def read_wav(path):
    with wave.open(str(path), "rb") as stream:
        assert stream.getparams()[:3] == (1, 2, RATE), path
        return np.frombuffer(stream.readframes(stream.getnframes()), dtype="<i2")


def write_wav(path, pcm):
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        stream.writeframes(pcm.astype("<i2").tobytes())


def media_id(actor, cue):
    node = actor.find(f".//Sound[@Name='HS_{cue}']")
    assert node is not None, "Not in the Wwise project: " + cue
    return int(node.find("ChildrenList/AudioFileSource/MediaIDList/MediaID").get("ID"))


def embedded_pcm(bank_media, key):
    """PCM16 mono samples of one media entry of this PCM bank."""
    wem = bank_media[key][2]
    parts = chunks(wem, 12)
    channels, = np.frombuffer(parts[b"fmt "][1][2:4], dtype="<u2")
    assert channels == 1, "Expected mono media"
    return np.frombuffer(parts[b"data"][1], dtype="<i2")


def baseline(path):
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest().upper().startswith(BASE_SHA), "Not the released 1.3.2 bank"
    return data


def repitch(signal, cents):
    ratio = 2 ** (cents / 1200)
    n = max(8, round(len(signal) / ratio))
    return np.interp(np.arange(n) * ratio, np.arange(len(signal)), signal, right=0.0)


def fit(signal, frames):
    """Exactly take 1's length: pad a shorter take, fade out a longer one."""
    if len(signal) < frames:
        return np.concatenate([signal, np.zeros(frames - len(signal))])
    signal = signal[:frames].copy()
    fade = min(round(.012 * RATE), frames // 4)
    signal[-fade:] *= np.linspace(1, 0, fade)
    return signal


def render(actor, base_bank):
    """Returns {take name: int16 pcm}, plus the shipped pcm per cue for the listening file."""
    old_media = media(base_bank)
    index_of = {name: i for i, name in enumerate(SYNTH_ROLES)}
    shipped, takes, origins = {}, {}, {}
    for cue, cents in TAKES.items():
        base = embedded_pcm(old_media, media_id(actor, cue))
        # The bank is what ships, so takes are cut from its media. (SpearImpact's checked-in WAV is an
        # older render than the bank's; check() keeps the shipped media either way.)
        if cue not in FROM_BANK and not np.array_equal(base, read_wav(SOURCE / (cue + ".wav"))):
            print("NOTE", cue, "source WAV differs from the shipped bank media; using the bank media")
        shipped[cue] = base
        reseed = False
        if cue in SYNTH_ROLES:
            duration, peak, kind = SYNTH_ROLES[cue]
            recipe = synth(cue, duration, peak, kind, index_of[cue])
            reseed = len(recipe) == len(base) and np.array_equal(recipe, base)
        base_f = base.astype(float) / 32768
        # Loudness over the sounding part only (BoltImpact carries trailing silence).
        active = np.flatnonzero(np.abs(base) > 0)
        sounding = base_f[:active[-1] + 1] if len(active) else base_f
        base_rms = math.sqrt(np.mean(sounding ** 2))
        base_peak = np.max(np.abs(base_f))
        for k, shift in zip((2, 3), cents):
            if cue == "BoltImpact":
                # Shipped BoltImpact is ChainHop at 0.82 gain; its takes follow the same ChainHop take.
                material = takes["ChainHop" + str(k)].astype(float) / 32768 * .82
                origin = "ChainHop take at 0.82 gain"
                take = fit(material, len(base))
            else:
                if reseed:
                    # +100 per take keeps (index % 5), so the role's chirp frequency matches take 1.
                    material = synth(cue, duration, peak, kind, index_of[cue] + 100 * (k - 1)).astype(float) / 32768
                    origin = f"shipped recipe, new seed, {shift:+d} cents"
                else:
                    material = base_f
                    origin = f"shipped audio, {shift:+d} cents"
                take = fit(repitch(material, shift), len(base))
                body = take[:len(sounding)] if len(sounding) <= len(take) else take
                gain = base_rms / max(math.sqrt(np.mean(body ** 2)), 1e-9)
                gain = min(gain, base_peak * 1.25 / max(np.max(np.abs(take)), 1e-9), .97 / max(np.max(np.abs(take)), 1e-9))
                take = take * gain
            ramp = min(96, len(take) // 8)  # 2 ms: exact-zero endpoints, no click
            take[:ramp] *= np.linspace(0, 1, ramp)
            take[-ramp:] *= np.linspace(1, 0, ramp)
            pcm = np.round(take * 32767).astype("<i2")
            assert len(pcm) == len(base) and pcm[0] == 0 and pcm[-1] == 0 and np.abs(pcm).max() < 32767
            assert not np.array_equal(pcm, base), cue + ": take equals the shipped audio"
            takes[cue + str(k)] = pcm
            origins[cue + str(k)] = origin
    return shipped, takes, origins


def author(actor_tree, takes):
    paths = {name: PROJECT / name / "Default Work Unit.wwu" for name in ("Events", "SoundBanks")}
    events, banks = ET.parse(paths["Events"]), ET.parse(paths["SoundBanks"])
    children = actor_tree.find(".//WorkUnit/ChildrenList")
    event_children = events.find(".//WorkUnit/ChildrenList")
    inclusion = banks.find(".//SoundBank[@Name='HollowSaint']/ObjectInclusionList")
    added = []
    for cue in TAKES:
        for k in (2, 3):
            role = cue + str(k)
            name = "HS_" + role
            assert actor_tree.find(f".//Sound[@Name='{name}']") is None, "Already authored: " + name
            # A copy of take 1 keeps its bus, attenuation, priority and mix trim.
            sound = copy.deepcopy(actor_tree.find(f".//Sound[@Name='HS_{cue}']"))
            sound.attrib.update(Name=name, ID=guid(name), ShortID=str(uuid.UUID(guid(name)).int & 0x3fffffff))
            audio = sound.find("ChildrenList/AudioFileSource")
            audio.attrib.update(Name=role, ID=guid(name + "/source"))
            audio.find("AudioFile").text = role + ".wav"
            audio.find("MediaIDList/MediaID").set("ID", str(uuid.UUID(guid(name + "/media")).int & 0x3fffffff))
            sound.find("ActiveSourceList/ActiveSource").attrib.update(Name=role, ID=audio.get("ID"))
            children.append(sound)
            event_name = "Play_" + name
            event = copy.deepcopy(events.find(f".//Event[@Name='Play_HS_{cue}']"))
            event.attrib.update(Name=event_name, ID=guid(event_name))
            action = event.find("ChildrenList/Action")
            action.set("ID", guid(event_name + "/action"))
            action.find("ReferenceList/Reference[@Name='Target']/ObjectRef").attrib.update(Name=name, ID=sound.get("ID"))
            event_children.append(event)
            ET.SubElement(inclusion, "ObjectRef", Name=event_name, ID=event.get("ID"),
                          WorkUnitID=events.find(".//WorkUnit").get("ID"), Origin="Manual", Filter="7")
            write_wav(SOURCE / (role + ".wav"), takes[role])
            write_wav(PROJECT / "Originals/SFX" / (role + ".wav"), takes[role])
            added.append(event_name)
    save(PROJECT / "Actor-Mixer Hierarchy/Default Work Unit.wwu", actor_tree)
    save(paths["Events"], events)
    save(paths["SoundBanks"], banks)
    event_path = ROOT / "art/audio/events.json"
    names = json.loads(event_path.read_text())
    assert not set(names) & set(added)
    event_path.write_text(json.dumps(sorted(names + added), indent=2) + "\n")


def listening_file(shipped, takes, out):
    """Each cue eight times: first the shipped sample repeated, then the three takes shuffled."""
    rng = np.random.default_rng(3)
    parts, marks, at = [], [], 0.0
    for cue in TAKES:
        pool = [shipped[cue], takes[cue + "2"], takes[cue + "3"]]
        active = np.flatnonzero(np.abs(pool[0]) > 0)
        spacing = max(.16, min(.6, (active[-1] + 1) / RATE * .9))
        for label, shuffled in (("shipped x8", False), ("three takes x8", True)):
            marks.append({"seconds": round(at, 2), "cue": cue, "version": label})
            track = np.zeros(round((7 * spacing) * RATE) + len(pool[0]), dtype=float)
            last = 0
            for i in range(8):
                pick = 0
                if shuffled:
                    pick = int(rng.integers(3)) if i == 0 else int(rng.choice([x for x in range(3) if x != last]))
                    last = pick
                start = round(i * spacing * RATE)
                track[start:start + len(pool[pick])] += pool[pick]
            parts += [np.clip(track, -32767, 32767), np.zeros(round(.5 * RATE))]
            at += len(track) / RATE + .5
    out.mkdir(parents=True, exist_ok=True)
    write_wav(out / "takes-listening.wav", np.concatenate(parts))
    (out / "takes-listening.json").write_text(json.dumps(marks, indent=2) + "\n")


def prepare(path):
    base = baseline(path)
    actor = ET.parse(PROJECT / "Actor-Mixer Hierarchy/Default Work Unit.wwu")
    shipped, takes, origins = render(actor, base)
    author(actor, takes)
    manifest_path = SOURCE / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    for role, pcm in takes.items():
        f = pcm.astype(float) / 32768
        manifest.append(dict(name=role, event="Play_HS_" + role, seconds=round(len(pcm) / RATE, 4), loop=False,
                             peak_dbfs=round(20 * math.log10(np.max(np.abs(f))), 2),
                             rms_dbfs=round(20 * math.log10(math.sqrt(np.mean(f * f))), 2), source=origins[role]))
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    listening_file(shipped, takes, ROOT / "art/audio/candidates/takes")
    print(f"SOUND_TAKES_PREPARED {len(takes)} takes of {len(TAKES)} cues; shipped sources untouched.")


def check(path):
    old, current = baseline(path), bytearray(BANK.read_bytes())
    before, after = media(old), media(current)
    old_objects, new_objects = hierarchy(old), hierarchy(current)
    assert all(new_objects.get(key) == record for key, record in old_objects.items()), "Existing bank routing changed"
    count = len(take_names())
    # Per take: one media entry, and a sound, an action and an event in the hierarchy.
    assert len(after) == len(before) + count, (len(before), len(after))
    assert len(new_objects) == len(old_objects) + 3 * count, (len(old_objects), len(new_objects))
    # Wwise may re-convert untouched recorded assets. Restore only identical-sized old slots.
    data_start = chunks(current)[b"DATA"][0]
    restored = 0
    for key, (_, size, wem) in before.items():
        offset, new_size, authored = after[key]
        assert new_size == size, ("Existing media size changed", key)
        if authored != wem:
            current[data_start + offset:data_start + offset + size] = wem
            restored += 1
    checked = media(current)
    assert all(checked[key][2] == value[2] for key, value in before.items())
    actor = ET.parse(PROJECT / "Actor-Mixer Hierarchy/Default Work Unit.wwu")
    inexact = 0
    for role in take_names():
        embedded = embedded_pcm(checked, media_id(actor, role)).astype(np.int32)
        source = read_wav(SOURCE / (role + ".wav")).astype(np.int32)
        # Wwise's PCM conversion lands one step (of 32768) low on some samples above half scale, so
        # the loud takes (SpearImpact, SpearBurst) are not bit-exact. One step is the whole allowance.
        assert len(embedded) == len(source), role + ": bank media length differs from its source"
        worst = int(np.abs(embedded - source).max())
        assert worst <= 1, f"{role}: bank media differs from its source by {worst} steps"
        inexact += int(worst > 0)
    BANK.write_bytes(current)
    result = dict(result="SOUND_TAKES_PASS", baseline_sha256=hashlib.sha256(old).hexdigest().upper(),
                  bank_sha256=hashlib.sha256(current).hexdigest().upper(), bank_bytes=len(current),
                  unchanged_media=len(before), unchanged_routing_objects=len(old_objects),
                  restored_media=restored, added_media=count, takes_within_one_step=inexact, cues_with_takes=len(TAKES),
                  limits="Offline source/bank validation; the in-game mix and feel need a playtest.")
    (ROOT / "art/audio/sound-takes-validation.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    {"prepare": prepare, "check": check}[sys.argv[1]](Path(sys.argv[2]))
