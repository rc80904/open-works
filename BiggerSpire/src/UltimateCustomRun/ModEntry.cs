using Godot;
using HarmonyLib;
using MegaCrit.Sts2.Core.Modding;

[assembly: System.Runtime.CompilerServices.InternalsVisibleTo("Smoke")]

namespace UltimateCustomRun;

[ModInitializer(nameof(Initialize))]
public static class ModEntry
{
    public const string HarmonyId = "vertopolka.UltimateCustomRun";

    public static void Initialize()
    {
        ApplyPatches();
        ThingsJourneyBossCompatibility.Initialize();
        QuickRestartCompatibility.Initialize();
        GD.Print("[UltimateCustomRun] 更大的尖塔已加载。");
    }

    internal static void ApplyPatches() => new Harmony(HarmonyId).PatchAll(typeof(ModEntry).Assembly);
}
