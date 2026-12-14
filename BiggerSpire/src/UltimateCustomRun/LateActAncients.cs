using HarmonyLib;
using MegaCrit.Sts2.Core.Models;
using MegaCrit.Sts2.Core.Models.Acts;
using MegaCrit.Sts2.Core.Models.Events;
using MegaCrit.Sts2.Core.Random;
using MegaCrit.Sts2.Core.Runs;

namespace UltimateCustomRun;

internal static class LateActAncients
{
    internal static void ReplaceOpeningAncients(RunState run, int firstIndex)
    {
        if (!ActRotation.IsExtendedStandard(run)) return;

        var rooms = run.Acts.Select(act => act.GetRoomsDebug()).ToArray();
        var appearances = rooms.Where(room => room.HasAncient)
            .CountBy(room => room.Ancient.Id).ToDictionary();
        for (var index = Math.Max(ActRotation.Default, firstIndex); index < run.Acts.Count; index++)
        {
            var room = rooms[index];
            var act = run.Acts[index];
            if (room.HasAncient ? room.Ancient is not Neow : act.Index != 0) continue;

            // First-slot maps can lack a non-opening Ancient. Borrow from the base game's later acts in that case.
            var pool = act.GetUnlockedAncients(run.UnlockState).Where(ancient => ancient is not Neow).ToList();
            if (pool.Count == 0)
            {
                pool.AddRange(ModelDb.Act<Hive>().GetUnlockedAncients(run.UnlockState));
                pool.AddRange(ModelDb.Act<Glory>().GetUnlockedAncients(run.UnlockState));
            }

            var candidates = pool.Where(ancient => ancient is not Neow)
                .DistinctBy(ancient => ancient.Id).OrderBy(ancient => ancient.Id).ToArray();
            if (candidates.Length == 0)
                candidates = [ModelDb.AncientEvent<Pael>(), ModelDb.AncientEvent<Nonupeipe>()];
            var fewest = candidates.Min(ancient => appearances.GetValueOrDefault(ancient.Id));
            var rng = new Rng(run.Rng.Seed, $"bigger_spire_ancient_{index}");
            var replacement = rng.NextItem(candidates.Where(ancient => appearances.GetValueOrDefault(ancient.Id) == fewest))!;
            room.Ancient = replacement;
            appearances[replacement.Id] = fewest + 1;
        }
    }
}

[HarmonyPatch(typeof(RunManager), nameof(RunManager.GenerateRooms))]
internal static class GenerateLateActAncientsPatch
{
    [HarmonyPriority(Priority.Last)]
    private static void Postfix(RunManager __instance)
    {
        if (__instance.DebugOnlyGetState() is { } run) LateActAncients.ReplaceOpeningAncients(run, ActRotation.Default);
    }
}

[HarmonyPatch(typeof(RunManager), "InitializeSavedRun")]
internal static class RestoreLateActAncientsPatch
{
    private static void Postfix(RunManager __instance)
    {
        if (__instance.DebugOnlyGetState() is { } run) LateActAncients.ReplaceOpeningAncients(run, run.CurrentActIndex + 1);
    }
}
