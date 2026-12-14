
using Godot;
using HarmonyLib;
using MegaCrit.Sts2.Core.Entities.Ascension;
using MegaCrit.Sts2.Core.Modding;
using MegaCrit.Sts2.Core.Models;
using MegaCrit.Sts2.Core.Models.Encounters;
using MegaCrit.Sts2.Core.Random;
using MegaCrit.Sts2.Core.Runs;

namespace UltimateCustomRun;

internal static class ExtendedBosses
{
    internal static bool RequiresTwo(IRunState run, int index) =>
        ActRotation.IsExtendedStandard(run) &&
        run.AscensionLevel >= (int)AscensionLevel.DoubleBoss &&
        index >= ActRotation.Default - 1 && index < run.Acts.Count;

    internal static void Assign(RunState run, int firstIndex, bool rotateExisting)
    {
        if (!ActRotation.IsExtendedStandard(run)) return;

        var lastAppearance = new Dictionary<ModelId, int>();
        var policy = new BossPoolPolicy();
        for (var index = 0; index < run.Acts.Count; index++)
        {
            var act = run.Acts[index];
            var firstBoss = act.BossEncounter;
            var secondBoss = act.SecondBossEncounter;
            var rotate = index >= firstIndex && rotateExisting;
            var addSecond = index >= firstIndex && secondBoss == null && RequiresTwo(run, index);
            if (rotate || addSecond)
            {
                var rng = new Rng(run.Rng.Seed, $"bigger_spire_boss_rotation_{index}");
                if (rotate)
                {
                    firstBoss = Pick(policy, rng, policy.GetPool(act, second: false), lastAppearance, firstBoss) ?? firstBoss;
                    act.SetBossEncounter(firstBoss);
                }
                if (secondBoss != null || addSecond)
                {
                    secondBoss = Pick(policy, rng, policy.GetPool(act, second: true), lastAppearance, secondBoss, firstBoss.Id)
                        ?? secondBoss ?? firstBoss;
                    // The policies above already account for other mods' pool filters and priorities.
                    act.GetRoomsDebug().SecondBoss = secondBoss;
                }
            }

            lastAppearance[firstBoss.Id] = index * 2;
            if (secondBoss != null) lastAppearance[secondBoss.Id] = index * 2 + 1;
        }
    }

    private static EncounterModel? Pick(BossPoolPolicy policy, Rng rng, IEnumerable<EncounterModel> source,
        Dictionary<ModelId, int> lastAppearance, EncounterModel? current, ModelId? otherBoss = null)
    {
        var eligible = source.Where(boss => boss is not DeprecatedEncounter).DistinctBy(boss => boss.Id).ToArray();
        var pool = eligible.Where(boss => boss.Id != otherBoss).ToArray();
        if (pool.Length == 0) return eligible.FirstOrDefault();

        var leastRecent = pool.Min(LastAppearance);
        var options = pool.Where(boss => LastAppearance(boss) == leastRecent).OrderBy(boss => boss.Id).ToArray();
        if (current != null && options.Any(boss => boss.Id == current.Id)) return current;
        return policy.Draw(rng, options);

        int LastAppearance(EncounterModel boss) => lastAppearance.GetValueOrDefault(boss.Id, -1);
    }
}

[HarmonyPatch(typeof(RunManager), nameof(RunManager.GenerateRooms))]
internal static class GenerateExtendedBossesPatch
{
    [HarmonyPostfix]
    [HarmonyPriority(Priority.Last)]
    private static void Postfix(RunManager __instance)
    {
        if (__instance.DebugOnlyGetState() is { } run) ExtendedBosses.Assign(run, 0, rotateExisting: true);
    }
}

[HarmonyPatch(typeof(RunManager), "InitializeSavedRun")]
internal static class RestoreExtendedBossesPatch
{
    private static void Postfix(RunManager __instance)
    {
        // Maps in progress may have been created by a release with only one boss.
        if (__instance.DebugOnlyGetState() is { } run)
            ExtendedBosses.Assign(run, run.CurrentActIndex + 1, rotateExisting: false);
    }
}

internal static class ThingsJourneyBossCompatibility
{
    private const string RailwayPlanType = "STS2_Things.Map.Journey.JourneyRailwayPlan";
    internal const string JourneyActType = "STS2_Things.Acts.ThingsJourney";

    internal static void Initialize()
    {
        if (!TryPatch()) ModManager.OnModDetected += OnModDetected;
    }

    private static void OnModDetected(Mod mod)
    {
        if (mod.manifest?.id == "STS2_Things" && mod.state == ModLoadState.Loaded && TryPatch())
            ModManager.OnModDetected -= OnModDetected;
    }

    private static bool TryPatch()
    {
        var type = AccessTools.TypeByName(RailwayPlanType);
        if (type == null) return false;

        var method = AccessTools.Method(type, "IsDualBossA10Active", [typeof(IRunState)]);
        if (method == null)
        {
            GD.PushWarning("[UltimateCustomRun] STS2 Things Journey A10 hook is unavailable.");
            return true;
        }

        new Harmony(ModEntry.HarmonyId).Patch(method,
            postfix: new HarmonyMethod(typeof(ThingsJourneyBossCompatibility), nameof(Postfix)));
        return true;
    }

    private static void Postfix(IRunState? __0, ref bool __result)
    {
        if (!__result && __0 is { } run && ExtendedBosses.RequiresTwo(run, run.CurrentActIndex) &&
            run.Act.GetType().FullName == JourneyActType)
        {
            // Journey owns its two boss paths. Enable its own bridge and reward transition.
            __result = true;
        }
    }
}
