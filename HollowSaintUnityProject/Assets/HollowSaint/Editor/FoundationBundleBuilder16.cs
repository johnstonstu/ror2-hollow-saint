using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;

namespace HollowSaint.Preview.Editor
{
    // Animation refinement pass: bundle15's model, controller and atlases with four refined clips.
    // tools/anim/refine16.py computes the changed keys (Source/refine16/clip-deltas.json); this
    // builder applies them to copies of the GameFoundation10r1 clips and binds the copies through
    // the override controller, like FoundationBundleBuilder12 did for the spear fingers. Every
    // other curve, key, event, state, mask and asset is retained and checked.
    public static class FoundationBundleBuilder16
    {
        internal const string Folder = "Assets/HollowSaint/GameFoundation16/";
        private const string Deltas = "Assets/HollowSaint/Source/refine16/clip-deltas.json";
        private static readonly StringBuilder report = new StringBuilder();

        [Serializable] private class Track { public string path; public string kind; public int[] frames; public float[] values; }
        [Serializable] private class ClipDelta { public string clip; public int frameCount; public float sampleRate; public Track[] tracks; }
        [Serializable] private class DeltaFile { public string source; public ClipDelta[] clips; }

        public static void RunBatch()
        {
            GameObject model = null;
            string reportPath = Path.GetFullPath("../artifacts/foundation/bundle16-report.txt");
            try
            {
                if (Directory.Exists(Folder)) throw new InvalidOperationException("Preserve existing " + Folder);
                var file = JsonUtility.FromJson<DeltaFile>(File.ReadAllText(Deltas));
                if (file == null || file.clips == null || file.clips.Length == 0) throw new InvalidOperationException("No clip deltas in " + Deltas);
                Directory.CreateDirectory(Folder); AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);

                model = UnityEngine.Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(FoundationBundleBuilder14.Folder + "mdlHollowSaint.prefab"));
                model.name = "mdlHollowSaint";
                var animator = model.GetComponent<Animator>();
                var previous = animator.runtimeAnimatorController as AnimatorOverrideController;
                if (!previous) throw new InvalidOperationException("bundle14 prefab has no override controller");
                string overridePath = Folder + "FittedTransitions.overrideController";
                if (!AssetDatabase.CopyAsset(AssetDatabase.GetAssetPath(previous), overridePath)) throw new InvalidOperationException("Override copy failed");
                var controller = AssetDatabase.LoadAssetAtPath<AnimatorOverrideController>(overridePath);
                var pairs = new List<KeyValuePair<AnimationClip, AnimationClip>>(); previous.GetOverrides(pairs);
                int keptBefore = pairs.Count(p => p.Value);

                foreach (var delta in file.clips)
                {
                    int index = pairs.FindIndex(p => p.Key && p.Key.name == delta.clip);
                    if (index < 0) throw new InvalidOperationException("Controller does not play " + delta.clip);
                    if (pairs[index].Value) throw new InvalidOperationException(delta.clip + " is already overridden; refine that copy instead");
                    var original = pairs[index].Key;
                    var copy = UnityEngine.Object.Instantiate(original); copy.name = original.name;
                    var touched = Apply(copy, delta);
                    VerifyRetained(original, copy, touched);
                    AssetDatabase.CreateAsset(copy, Folder + delta.clip + ".anim");
                    pairs[index] = new KeyValuePair<AnimationClip, AnimationClip>(original, copy);
                    report.AppendLine(delta.clip + ": tracks=" + delta.tracks.Length + " curves=" + touched.Count + " frames=" + delta.frameCount);
                }
                controller.ApplyOverrides(pairs);
                EditorUtility.SetDirty(controller);
                var check = new List<KeyValuePair<AnimationClip, AnimationClip>>(); controller.GetOverrides(check);
                int kept = check.Count(p => p.Value);
                if (kept != keptBefore + file.clips.Length) throw new InvalidOperationException("Override clips: " + kept + ", expected " + (keptBefore + file.clips.Length));
                report.AppendLine("override clips: " + keptBefore + " kept + " + file.clips.Length + " refined");

                animator.runtimeAnimatorController = controller;
                AssetDatabase.SaveAssets();
                PrefabUtility.SaveAsPrefabAsset(model, Folder + "mdlHollowSaint.prefab"); AssetDatabase.SaveAssets();

                string output = Path.GetFullPath("../artifacts/foundation/bundle16"); Directory.CreateDirectory(output);
                var assets = new List<string> { Folder + "mdlHollowSaint.prefab", "Assets/HollowSaint/GameFoundation11/mdlConduitSpear.prefab" };
                var atlases = Directory.GetFiles(FoundationBundleBuilder15.Folder, "*.asset").Select(p => p.Replace('\\', '/')).ToArray();
                if (atlases.Length != 7) throw new InvalidOperationException("Expected the 7 bundle15 atlases, found " + atlases.Length);
                assets.AddRange(atlases);
                var result = BuildPipeline.BuildAssetBundles(output, new[] { new AssetBundleBuild { assetBundleName = "hollowsaintassets", assetNames = assets.ToArray() } }, BuildAssetBundleOptions.ChunkBasedCompression, BuildTarget.StandaloneWindows64);
                if (!result) throw new InvalidOperationException("Bundle build returned no manifest");
                File.WriteAllText(reportPath, "SUCCESS\n" + report + "prefab/controller from GameFoundation14, atlases from GameFoundation15\n");
                EditorApplication.Exit(0);
            }
            catch (Exception error) { Debug.LogException(error); File.WriteAllText(reportPath, "FAILED\n" + report + error); EditorApplication.Exit(1); }
            finally { if (model) UnityEngine.Object.DestroyImmediate(model); }
        }

        private static string Key(EditorCurveBinding b) { return b.path + "|" + b.propertyName; }

        /// <summary>Replaces the listed keys. A changed key and its two neighbours get smooth
        /// (central difference) tangents; all other keys keep their imported tangents.</summary>
        private static HashSet<string> Apply(AnimationClip clip, ClipDelta delta)
        {
            var touched = new HashSet<string>();
            var bindings = AnimationUtility.GetCurveBindings(clip);
            foreach (var track in delta.tracks)
            {
                bool rotation = track.kind == "rot";
                string property = rotation ? "m_LocalRotation." : "m_LocalPosition.";
                string channelNames = rotation ? "xyzw" : "xyz";
                int width = channelNames.Length;
                if (track.values.Length != track.frames.Length * width) throw new InvalidOperationException(delta.clip + " " + track.path + ": value count");
                for (int c = 0; c < width; c++)
                {
                    string name = property + channelNames[c];
                    var found = bindings.Where(b => b.type == typeof(Transform) && b.path == track.path && b.propertyName == name).ToArray();
                    if (found.Length != 1) throw new InvalidOperationException(delta.clip + ": no curve " + track.path + "/" + name);
                    var old = AnimationUtility.GetEditorCurve(clip, found[0]);
                    var keys = old.keys;
                    if (keys.Length != delta.frameCount) throw new InvalidOperationException(delta.clip + " " + track.path + ": " + keys.Length + " keys, expected " + delta.frameCount);
                    for (int i = 0; i < keys.Length; i++)
                        if (Mathf.Abs(keys[i].time - i / delta.sampleRate) > 0.0001f) throw new InvalidOperationException(delta.clip + " " + track.path + ": key " + i + " is off the frame grid");
                    var retangent = new HashSet<int>();
                    for (int k = 0; k < track.frames.Length; k++)
                    {
                        int frame = track.frames[k];
                        if (frame <= 0 || frame >= keys.Length - 1) throw new InvalidOperationException(delta.clip + ": end frames must not change");
                        keys[frame].value = track.values[k * width + c];
                        retangent.Add(frame - 1); retangent.Add(frame); retangent.Add(frame + 1);
                    }
                    foreach (int i in retangent)
                    {
                        // The side of an end key that faces outside the clip keeps its imported tangent.
                        int lo = Math.Max(i - 1, 0), hi = Math.Min(i + 1, keys.Length - 1);
                        float slope = (keys[hi].value - keys[lo].value) / (keys[hi].time - keys[lo].time);
                        if (i > 0) keys[i].inTangent = slope;
                        if (i < keys.Length - 1) keys[i].outTangent = slope;
                    }
                    var curve = new AnimationCurve(keys) { preWrapMode = old.preWrapMode, postWrapMode = old.postWrapMode };
                    AnimationUtility.SetEditorCurve(clip, found[0], curve);
                    touched.Add(Key(found[0]));
                }
            }
            return touched;
        }

        private static void VerifyRetained(AnimationClip original, AnimationClip copy, HashSet<string> touched)
        {
            if (Mathf.Abs(original.length - copy.length) > 0.00001f) throw new InvalidOperationException(original.name + ": duration changed");
            if (original.isLooping != copy.isLooping) throw new InvalidOperationException(original.name + ": loop flag changed");
            if (AnimationUtility.GetAnimationEvents(original).Length != AnimationUtility.GetAnimationEvents(copy).Length) throw new InvalidOperationException(original.name + ": events changed");
            var before = AnimationUtility.GetCurveBindings(original); var after = AnimationUtility.GetCurveBindings(copy);
            if (before.Length != after.Length) throw new InvalidOperationException(original.name + ": curve count changed");
            foreach (var binding in before)
            {
                var a = AnimationUtility.GetEditorCurve(original, binding); var b = AnimationUtility.GetEditorCurve(copy, binding);
                if (b == null || a.length != b.length) throw new InvalidOperationException(original.name + ": curve lost " + binding.path + "/" + binding.propertyName);
                if (touched.Contains(Key(binding)))
                {
                    // seams: the first and last poses of an edited curve are exactly as imported
                    if (a.keys[0].value != b.keys[0].value || a.keys[a.length - 1].value != b.keys[b.length - 1].value)
                        throw new InvalidOperationException(original.name + ": end key changed on " + binding.path + "/" + binding.propertyName);
                }
                else if (!a.keys.SequenceEqual(b.keys)) throw new InvalidOperationException(original.name + ": unrelated curve changed: " + binding.path + "/" + binding.propertyName);
            }
        }
    }
}
