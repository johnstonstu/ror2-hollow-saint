using System;
using System.Collections.Generic;
using UnityEngine;

namespace HollowSaint
{
    internal static class FoundationMaterials
    {
        // Temporary game-facing tuning. The Unity art proof keeps its original materials.
        private const float MaxEmission = 0.9f;

        internal static void Apply(GameObject model)
        {
            var replacements = new Dictionary<Material, Material>();
            int rearCount = 0;
            int emissionCount = 0;
            int floorCount = 0;

            foreach (var renderer in model.GetComponentsInChildren<Renderer>(true))
            {
                var materials = renderer.sharedMaterials;
                bool changed = false;
                for (int i = 0; i < materials.Length; i++)
                {
                    var source = materials[i];
                    if (!source) continue;
                    if (!replacements.TryGetValue(source, out var tuned))
                    {
                        tuned = Tune(source, ref rearCount, ref emissionCount, ref floorCount);
                        replacements.Add(source, tuned);
                    }
                    if (tuned == source) continue;
                    materials[i] = tuned;
                    changed = true;
                }
                if (changed) renderer.sharedMaterials = materials;
            }

            int haloCount = ApplyHaloBone(model);
            Plugin.Log.LogInfo("Foundation material pass: rear=" + rearCount +
                " emissive=" + emissionCount + " valueFloor=" + floorCount + " haloBone=" + haloCount + " model=" + model.name);
        }

        /// <summary>Bone/ivory for the halo segments (art direction: bone, not the atlas maroon).
        /// Gap lights and other emissive pieces keep their glow.</summary>
        internal static readonly Color HaloBone = new Color(0.86f, 0.82f, 0.72f, 1f);

        private static int ApplyHaloBone(GameObject model)
        {
            var boneMats = new Dictionary<Material, Material>();
            int count = 0;
            var names = new List<string>();
            foreach (var renderer in model.GetComponentsInChildren<Renderer>(true))
            {
                if (renderer is ParticleSystemRenderer || renderer is LineRenderer || renderer is TrailRenderer) continue;
                if (!IsHalo(renderer, model.transform)) continue;
                var materials = renderer.sharedMaterials;
                bool changed = false;
                for (int i = 0; i < materials.Length; i++)
                {
                    var source = materials[i];
                    if (!source) continue;
                    Color emission = source.HasProperty("_EmissionColor") ? source.GetColor("_EmissionColor") : Color.black;
                    string n = source.name.ToLowerInvariant();
                    if (emission.maxColorComponent > 0.25f || n.Contains("cyan") || n.Contains("gap") || n.Contains("light") || n.Contains("conductor"))
                        continue;
                    if (!boneMats.TryGetValue(source, out var bone))
                    {
                        bone = new Material(source) { name = source.name + " (halo bone)" };
                        bone.mainTexture = null;
                        bone.color = HaloBone;
                        if (bone.HasProperty("_EmissionColor")) bone.SetColor("_EmissionColor", Color.black);
                        bone.DisableKeyword("_EMISSION");
                        boneMats.Add(source, bone);
                    }
                    materials[i] = bone;
                    changed = true;
                }
                if (changed) { renderer.sharedMaterials = materials; count++; if (names.Count < 8) names.Add(renderer.name); }
            }
            if (count > 0) Plugin.Log.LogInfo("HOLLOW_SAINT_HALO_BONE renderers=" + count + " e.g. " + string.Join(", ", names));
            else Plugin.Log.LogWarning("HOLLOW_SAINT_HALO_BONE no halo renderers found under halo bones");
            return count;
        }

        private static bool IsHalo(Renderer renderer, Transform root)
        {
            for (var t = renderer.transform; t != null && t != root; t = t.parent)
                if (t.name.IndexOf("halo", StringComparison.OrdinalIgnoreCase) >= 0) return true;
            if (renderer is SkinnedMeshRenderer skinned && skinned.bones != null && skinned.bones.Length > 0)
            {
                foreach (var b in skinned.bones)
                    if (b == null || b.name.IndexOf("halo", StringComparison.OrdinalIgnoreCase) < 0) return false;
                return true;
            }
            return false;
        }

        private static Material Tune(Material source, ref int rearCount, ref int emissionCount, ref int floorCount)
        {
            bool rear = source.name.IndexOf("posterior_graphite", StringComparison.OrdinalIgnoreCase) >= 0;
            Color emission = source.HasProperty("_EmissionColor")
                ? source.GetColor("_EmissionColor") : Color.black;
            bool emissionMapped = source.HasProperty("_EmissionMap") && source.GetTexture("_EmissionMap");
            bool glowing = source.IsKeywordEnabled("_EMISSION") && !emissionMapped;
            bool bright = emission.maxColorComponent > MaxEmission;
            var floor = source.HasProperty("_Color")
                ? FoundationValueFloor.Evaluate(source.name, source.color, source.mainTexture && !rear,
                    source.HasProperty("_Metallic") ? source.GetFloat("_Metallic") : 0f,
                    source.HasProperty("_Glossiness") ? source.GetFloat("_Glossiness") : 0f,
                    glowing ? emission.maxColorComponent : 0f)
                : default(FoundationValueFloor.Result);
            if (!rear && !bright && !floor.Changed) return source;

            var tuned = new Material(source) { name = source.name + " (Hollow Saint game)" };
            if (rear)
            {
                // The atlas-backed rear material is washed out in the game preview, so it stays a
                // solid surface. It takes the value floor's slate instead of the old near-black.
                tuned.mainTexture = null;
                tuned.color = FoundationValueFloor.Slate;
                tuned.SetTexture("_EmissionMap", null);
                tuned.SetColor("_EmissionColor", Color.black);
                tuned.DisableKeyword("_EMISSION");
                rearCount++;
            }
            else if (floor.Changed) tuned.color = floor.Albedo;
            if (floor.Changed)
            {
                if (tuned.HasProperty("_Metallic")) tuned.SetFloat("_Metallic", floor.Metallic);
                if (tuned.HasProperty("_Glossiness")) tuned.SetFloat("_Glossiness", floor.Smoothness);
                floorCount++;
            }
            if (!rear && bright)
            {
                tuned.SetColor("_EmissionColor", emission * (MaxEmission / emission.maxColorComponent));
                emissionCount++;
            }
            return tuned;
        }
    }
}
