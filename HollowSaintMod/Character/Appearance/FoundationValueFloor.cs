using System;
using UnityEngine;

namespace HollowSaint
{
    /// <summary>
    /// Game-facing value floor for the authored near-black surfaces (graphite plates, hands,
    /// rear torso, tabard cloth). The art proof authored graphite at about 0.02 with 0.78
    /// metallic. A metal that dark has almost no diffuse response and RoR2 stages give it
    /// nothing to reflect, so from the gameplay camera the torso, hands and back rendered as a
    /// flat black cut-out. This lifts them to a dark slate that still reads as the darkest
    /// value on the body but takes light and shows form.
    /// Decision only: no Unity objects, so tools/ValueFloorChecks links this file directly.
    /// Material colours are sRGB values, as Unity material colours are.
    /// Skin variants set their own colour, metallic and smoothness, so only the default skin changes.
    /// </summary>
    internal static class FoundationValueFloor
    {
        internal static readonly Color Slate = new Color(0.19f, 0.23f, 0.27f, 1f);
        internal static readonly Color Cloth = new Color(0.15f, 0.125f, 0.115f, 1f);
        /// <summary>Flat colours darker than this are lifted; anything lighter was a deliberate choice.</summary>
        internal const float DarkBelow = 0.06f;
        /// <summary>Atlas graphite texels are already near 0.15; a multiplier keeps their painted detail.</summary>
        internal const float TexturedLift = 1.5f;
        internal const float MaxMetallic = 0.3f, MinSmoothness = 0.4f;
        /// <summary>Emissive pieces are lights, not plates, and keep their authored values.</summary>
        internal const float LightEmission = 0.25f;

        internal enum Surface { Unchanged, Graphite, Cloth }

        internal readonly struct Result
        {
            internal readonly Surface Kind;
            internal readonly Color Albedo;
            internal readonly float Metallic, Smoothness;
            internal bool Changed => Kind != Surface.Unchanged;
            internal Result(Surface kind, Color albedo, float metallic, float smoothness)
            { Kind = kind; Albedo = albedo; Metallic = metallic; Smoothness = smoothness; }
        }

        internal static Surface Classify(string materialName, float flatEmissionMax)
        {
            if (flatEmissionMax > LightEmission) return Surface.Unchanged;
            string n = (materialName ?? "").ToLowerInvariant();
            // The mixed "ceramic graphite and cyan" atlas material carries ivory too; leave it alone.
            if (n.Contains("graphite") && !n.Contains("ceramic")) return Surface.Graphite;
            if (n.Contains("tabard") && !n.Contains("trim")) return Surface.Cloth;
            return Surface.Unchanged;
        }

        /// <param name="flatEmissionMax">Largest emission channel when the material glows without an
        /// emission map; 0 for mapped or disabled emission.</param>
        internal static Result Evaluate(string materialName, Color albedo, bool textured, float metallic,
            float smoothness, float flatEmissionMax)
        {
            var kind = Classify(materialName, flatEmissionMax);
            if (kind == Surface.Unchanged) return new Result(kind, albedo, metallic, smoothness);
            Color lifted = albedo;
            if (textured) lifted = new Color(albedo.r * TexturedLift, albedo.g * TexturedLift, albedo.b * TexturedLift, albedo.a);
            else if (Math.Max(albedo.r, Math.Max(albedo.g, albedo.b)) < DarkBelow)
                lifted = kind == Surface.Cloth ? Cloth : Slate;
            if (kind == Surface.Cloth) return new Result(kind, lifted, metallic, smoothness);
            return new Result(kind, lifted, Math.Min(metallic, MaxMetallic), Math.Max(smoothness, MinSmoothness));
        }
    }
}
