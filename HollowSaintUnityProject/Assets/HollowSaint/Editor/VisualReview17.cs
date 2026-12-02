using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace HollowSaint.Preview.Editor
{
    /// <summary>
    /// Batch preview stills for visual review. Two jobs, both read-only on project assets:
    ///   1. Default skin before / after the dark-plate value floor. The numbers mirror
    ///      HollowSaintMod/Character/Appearance/FoundationValueFloor.cs; keep them in step.
    ///   2. GameFoundation16 refined clips beside their GameFoundation10r1 originals.
    /// Preview lighting is flat ambient plus one sun with no reflection probe. It approximates
    /// a RoR2 stage; it is not the game's renderer and is not gameplay evidence.
    /// </summary>
    public static class VisualReview17
    {
        private const string Prefab = "Assets/HollowSaint/GameFoundation16/mdlHollowSaint.prefab";
        private static string OutDir => Path.GetFullPath("../artifacts/visual-review01/unity");

        public static void RunBatch()
        {
            int code = 0;
            try
            {
                Directory.CreateDirectory(OutDir);
                RenderValueFloor();
                if (Environment.GetEnvironmentVariable("HS_REVIEW_CLIPS") == "1") RenderClips();
                File.WriteAllText(Path.Combine(OutDir, "done.txt"), DateTime.UtcNow.ToString("o"));
            }
            catch (Exception error)
            {
                Directory.CreateDirectory(OutDir);
                File.WriteAllText(Path.Combine(OutDir, "error.txt"), error.ToString());
                Debug.LogError("VisualReview17 failed: " + error);
                code = 1;
            }
            EditorApplication.Exit(code);
        }

        // ---- mirror of FoundationValueFloor (mod) ----
        private const float DarkBelow = 0.06f, TexturedLift = 1.5f, MaxMetallic = 0.3f, MinGloss = 0.4f;
        private static readonly Color Slate = new Color(0.19f, 0.23f, 0.27f, 1f);
        private static readonly Color Cloth = new Color(0.15f, 0.125f, 0.115f, 1f);

        private static Material Floor(Material s)
        {
            if (!s || !s.HasProperty("_Color")) return s;
            Color e = s.IsKeywordEnabled("_EMISSION") && s.HasProperty("_EmissionColor") && !s.GetTexture("_EmissionMap")
                ? s.GetColor("_EmissionColor") : Color.black;
            if (e.maxColorComponent > 0.25f) return s;
            string n = s.name.ToLowerInvariant();
            bool graphite = n.Contains("graphite") && !n.Contains("ceramic");
            bool cloth = n.Contains("tabard") && !n.Contains("trim");
            if (!graphite && !cloth) return s;
            var m = new Material(s) { name = s.name + " (value floor)" };
            if (m.mainTexture) m.color = new Color(TexturedLift, TexturedLift, TexturedLift, 1f);
            else if (s.color.maxColorComponent < DarkBelow) m.color = cloth ? Cloth : Slate;
            if (graphite)
            {
                m.SetFloat("_Metallic", Mathf.Min(s.GetFloat("_Metallic"), MaxMetallic));
                m.SetFloat("_Glossiness", Mathf.Max(s.GetFloat("_Glossiness"), MinGloss));
            }
            return m;
        }

        private static void Stage(Color background)
        {
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var key = new GameObject("Sun").AddComponent<Light>();
            key.type = LightType.Directional; key.intensity = 1.0f; key.color = new Color(1f, 0.97f, 0.9f);
            key.transform.rotation = Quaternion.Euler(50, -30, 0);
            RenderSettings.ambientMode = UnityEngine.Rendering.AmbientMode.Flat;
            RenderSettings.ambientLight = new Color(0.36f, 0.42f, 0.5f);
            RenderSettings.defaultReflectionMode = UnityEngine.Rendering.DefaultReflectionMode.Custom;
            RenderSettings.customReflection = null;
            RenderSettings.reflectionIntensity = 0f;
        }

        private static Camera MakeCamera(int w, int h, Color background)
        {
            var cam = new GameObject("Cam").AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = background;
            cam.fieldOfView = 28f;
            cam.allowHDR = false;
            cam.targetTexture = new RenderTexture(w, h, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { antiAliasing = 4 };
            return cam;
        }

        private static void Shoot(Camera cam, string file)
        {
            cam.Render();
            var rt = cam.targetTexture;
            RenderTexture.active = rt;
            var tex = new Texture2D(rt.width, rt.height, TextureFormat.RGB24, false);
            tex.ReadPixels(new Rect(0, 0, rt.width, rt.height), 0, 0);
            tex.Apply();
            File.WriteAllBytes(Path.Combine(OutDir, file), tex.EncodeToPNG());
            RenderTexture.active = null;
            UnityEngine.Object.DestroyImmediate(tex);
        }

        private static Bounds BodyBounds(GameObject go)
        {
            var rs = go.GetComponentsInChildren<Renderer>().Where(r => !(r is ParticleSystemRenderer)).ToArray();
            var b = rs[0].bounds;
            foreach (var r in rs) b.Encapsulate(r.bounds);
            return b;
        }

        private static void Aim(Camera cam, Bounds b, float yaw, float pitch, float distance)
        {
            cam.transform.position = b.center + Quaternion.Euler(pitch, yaw, 0f) * Vector3.back * distance;
            cam.transform.LookAt(b.center);
        }

        private static void RenderValueFloor()
        {
            var sky = new Color(0.47f, 0.58f, 0.66f);
            Stage(sky);
            var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(Prefab);
            if (!prefab) throw new InvalidOperationException("Missing " + Prefab);
            var idle = AssetDatabase.LoadAssetAtPath<AnimationClip>("Assets/HollowSaint/GameFoundation10r1/Clips/Idle_combat.anim");
            var cam = MakeCamera(720, 960, sky);
            var report = new List<string>();
            foreach (bool after in new[] { false, true })
            {
                var go = UnityEngine.Object.Instantiate(prefab);
                if (idle) idle.SampleAnimation(go, 0f);
                if (after)
                {
                    var cache = new Dictionary<Material, Material>();
                    foreach (var r in go.GetComponentsInChildren<Renderer>())
                        r.sharedMaterials = r.sharedMaterials.Select(m =>
                        {
                            if (!m) return m;
                            Material t;
                            if (!cache.TryGetValue(m, out t)) { t = Floor(m); cache[m] = t; if (t != m) report.Add(m.name + " -> color " + t.color + " metallic " + t.GetFloat("_Metallic") + " gloss " + t.GetFloat("_Glossiness")); }
                            return t;
                        }).ToArray();
                }
                var b = BodyBounds(go);
                string tag = after ? "after" : "before";
                // The model faces +Z; yaw 0 looks at its back (the gameplay camera).
                Aim(cam, b, 0f, 14f, 6.2f); Shoot(cam, "floor-" + tag + "-back.png");
                Aim(cam, b, 35f, 14f, 6.2f); Shoot(cam, "floor-" + tag + "-back34.png");
                Aim(cam, b, 180f, 6f, 6.2f); Shoot(cam, "floor-" + tag + "-front.png");
                Aim(cam, b, 215f, 6f, 6.2f); Shoot(cam, "floor-" + tag + "-front34.png");
                UnityEngine.Object.DestroyImmediate(go);
            }
            File.WriteAllLines(Path.Combine(OutDir, "floor-materials.txt"), report);
        }

        private static void RenderClips()
        {
            var bg = new Color(0.5f, 0.52f, 0.55f);
            Stage(bg);
            var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(Prefab);
            var cam = MakeCamera(360, 480, bg);
            const int cells = 8;
            foreach (string name in new[] { "Arc_Step_left_end", "Arc_Step_right_end", "Idle_combat_fidget", "Idle_fidget_2" })
            {
                var before = AssetDatabase.LoadAssetAtPath<AnimationClip>("Assets/HollowSaint/GameFoundation10r1/Clips/" + name + ".anim");
                var after = AssetDatabase.LoadAssetAtPath<AnimationClip>("Assets/HollowSaint/GameFoundation16/" + name + ".anim");
                if (!before || !after) throw new InvalidOperationException("Missing clip pair " + name);
                bool step = name.StartsWith("Arc_Step", StringComparison.Ordinal);
                foreach (var pair in new[] { new KeyValuePair<string, AnimationClip>("orig", before), new KeyValuePair<string, AnimationClip>("new", after) })
                {
                    var go = UnityEngine.Object.Instantiate(prefab);
                    pair.Value.SampleAnimation(go, 0f);
                    var b = BodyBounds(go);
                    for (int i = 0; i < cells; i++)
                    {
                        // Arc Step ends changed on frames 1-2, so sample the first frames one by one.
                        float t = step ? Mathf.Min(i / pair.Value.frameRate, pair.Value.length)
                            : pair.Value.length * i / (cells - 1);
                        pair.Value.SampleAnimation(go, t);
                        Aim(cam, b, 205f, 6f, 6.6f); Shoot(cam, "clip-" + name + "-" + pair.Key + "-front-" + i + ".png");
                        Aim(cam, b, step ? 180f : 270f, 6f, 6.6f); Shoot(cam, "clip-" + name + "-" + pair.Key + "-alt-" + i + ".png");
                    }
                    File.AppendAllText(Path.Combine(OutDir, "clips.txt"), name + " " + pair.Key + " length=" + pair.Value.length + " fps=" + pair.Value.frameRate + "\n");
                    UnityEngine.Object.DestroyImmediate(go);
                }
            }
        }
    }
}
