using System;
using HollowSaint;
using UnityEngine;

// Success criteria (decided before the code):
//  1. Every authored near-black plate, hand and cloth material ends between 0.15 and 0.30 at its
//     brightest channel: visibly lit, still the darkest value on the body.
//  2. Graphite stops being a dark metal (metallic <= 0.3) and gets a highlight (smoothness >= 0.4).
//  3. Ivory, copper, the mixed ivory/graphite atlas and every light keep their authored values exactly.
//  4. Atlas-backed graphite keeps its texture detail: a bounded multiplier, never a flat replacement.
//  5. Graphite stays cool and cloth stays warm, so the two dark families still separate.
// Inputs are the shipped values from Generated03/Materials. This checks the decision, not the
// rendered result: GPU appearance needs the Unity preview and a playtest.
public static class ValueFloorChecks
{
    private static int checks;
    private static void Check(bool value, string message) { checks++; if (!value) throw new Exception(message); }
    private static float Max(Color c) => Math.Max(c.r, Math.Max(c.g, c.b));
    private static bool Same(Color a, Color b) => a.r == b.r && a.g == b.g && a.b == b.b && a.a == b.a;

    public static void Main()
    {
        var graphite = new Color(0.014f, 0.02f, 0.024f);
        var white = new Color(1f, 1f, 1f);

        var flat = FoundationValueFloor.Evaluate("HYBRID_graphite", graphite, false, 0.78f, 0.17f, 0f);
        Check(flat.Kind == FoundationValueFloor.Surface.Graphite, "flat graphite recognized");
        Check(Max(flat.Albedo) >= 0.15f && Max(flat.Albedo) <= 0.30f, "flat graphite lands in the dark-but-lit band");
        Check(flat.Albedo.b > flat.Albedo.r, "graphite stays cool");
        Check(flat.Metallic <= 0.3f && flat.Smoothness >= 0.4f, "graphite is no longer a dark mirror");
        Check(flat.Albedo.a == 1f, "opaque");

        foreach (string name in new[] { "HYBRID_graphite_Unity_body", "HYBRID_posterior_graphite___retained_texture_seam_blend_Unity_body" })
        {
            var atlas = FoundationValueFloor.Evaluate(name, white, true, 0.78f, 0.17f, 0f);
            Check(atlas.Changed, name + " lifted");
            Check(atlas.Albedo.r > 1f && atlas.Albedo.r <= 2f && atlas.Albedo.r == atlas.Albedo.g && atlas.Albedo.g == atlas.Albedo.b,
                "atlas graphite takes a bounded neutral multiplier");
            // Atlas graphite texels are about (0.12, 0.157, 0.176) in sRGB.
            float texel = 0.176f * atlas.Albedo.b;
            Check(texel >= 0.15f && texel <= 0.30f, "atlas graphite lands in the same band as flat graphite");
            Check(atlas.Metallic <= 0.3f && atlas.Smoothness >= 0.4f, "atlas graphite surface response");
        }

        var cloth = FoundationValueFloor.Evaluate("V11_tabard_cloth", new Color(0.03f, 0.028f, 0.027f), false, 0f, 0.14f, 0f);
        Check(cloth.Kind == FoundationValueFloor.Surface.Cloth, "cloth recognized");
        Check(Max(cloth.Albedo) >= 0.15f && Max(cloth.Albedo) <= 0.30f, "cloth lands in the band");
        Check(cloth.Albedo.r > cloth.Albedo.b, "cloth stays warm");
        Check(cloth.Metallic == 0f && cloth.Smoothness == 0.14f, "cloth stays matte");
        Check(Max(cloth.Albedo) < Max(flat.Albedo), "cloth remains darker than plates");

        // Untouched families: name, colour, textured, metallic, smoothness, flat emission.
        var untouched = new (string, Color, bool, float, float, float)[]
        {
            ("HYBRID_source_texture___ceramic_graphite_and_cyan_Unity_body", white, true, 0.06f, 0.43f, 0f),
            ("HYBRID_warm_ivory", new Color(0.72f, 0.68f, 0.56f), false, 0.05f, 0.48f, 0f),
            ("HYBRID_warm_ivory_Unity_body", white, true, 0.05f, 0.48f, 0f),
            ("V12_ivory_ceramic_plate", new Color(0.72f, 0.68f, 0.56f), false, 0f, 0.54f, 0f),
            ("V11_aged_copper_blocks", new Color(0.3f, 0.125f, 0.055f), false, 0.18f, 0.5f, 0f),
            ("V11_tabard_copper_trim", new Color(0.4f, 0.17f, 0.055f), false, 0.65f, 0.62f, 0f),
            ("HYBRID_cyan_conductor", new Color(0.016f, 0.68f, 0.87f), false, 0.05f, 0.72f, 4.35f),
            ("V11_cyan_conductor_light", new Color(0.35f, 0.9f, 1f), false, 0f, 0.7f, 6f),
            ("V11_cyan_core_hot", new Color(0.55f, 0.95f, 1f), false, 0f, 0.8f, 4f),
            ("V11_halo_gap_light", new Color(0.2f, 0.8f, 1f), false, 0f, 0.75f, 5f),
            ("V11_halo_top_gap_light", new Color(0.2f, 0.8f, 1f), false, 0f, 0.75f, 2.2f),
            (null, graphite, false, 0.78f, 0.17f, 0f),
        };
        foreach (var u in untouched)
        {
            var r = FoundationValueFloor.Evaluate(u.Item1, u.Item2, u.Item3, u.Item4, u.Item5, u.Item6);
            Check(!r.Changed, (u.Item1 ?? "null") + " left alone");
            Check(Same(r.Albedo, u.Item2) && r.Metallic == u.Item4 && r.Smoothness == u.Item5, (u.Item1 ?? "null") + " values returned exactly");
        }

        // A graphite-named piece that glows is a light and keeps its values.
        Check(!FoundationValueFloor.Evaluate("HYBRID_graphite", graphite, false, 0.78f, 0.17f, 1f).Changed, "glowing graphite-named piece is a light");
        // A flat graphite that was already authored lighter keeps its colour but still loses the dark-metal response.
        var lighter = FoundationValueFloor.Evaluate("HYBRID_graphite", new Color(0.2f, 0.2f, 0.2f), false, 0.78f, 0.17f, 0f);
        Check(Same(lighter.Albedo, new Color(0.2f, 0.2f, 0.2f)) && lighter.Metallic <= 0.3f, "deliberately lighter colours are not overwritten");
        // Already matte and glossy enough: metallic and smoothness never move the wrong way.
        var gentle = FoundationValueFloor.Evaluate("HYBRID_graphite", graphite, false, 0.1f, 0.7f, 0f);
        Check(gentle.Metallic == 0.1f && gentle.Smoothness == 0.7f, "floor never raises metallic or lowers smoothness");

        Console.WriteLine("PASS: " + checks + " value floor assertions. Decision only; GPU appearance not tested.");
    }
}
namespace UnityEngine
{
    public struct Color
    {
        public float r, g, b, a;
        public Color(float r, float g, float b, float a = 1) { this.r = r; this.g = g; this.b = b; this.a = a; }
    }
}
