using HarmonyLib;
using MegaCrit.Sts2.Core.Models;
using MegaCrit.Sts2.Core.Runs;

namespace UltimateCustomRun;

[HarmonyPatch(typeof(RunManager), nameof(RunManager.GenerateRooms))]
internal static class EliteRotation
{
    internal const int OpeningCount = 3;

    [HarmonyPriority(Priority.Last)]
    private static void Postfix(RunManager __instance)
    {
        if (__instance.DebugOnlyGetState() is { } run) Arrange(run);
    }

    internal static void Arrange(RunState run)
    {
        if (!ActRotation.IsExtendedStandard(run)) return;

        var historyByMap = new Dictionary<ModelId, Dictionary<ModelId, int>>();
        for (var index = 0; index < run.Acts.Count; index++)
        {
            var act = run.Acts[index];
            var encounters = act.GetRoomsDebug().eliteEncounters;
            if (historyByMap.TryGetValue(act.Id, out var recent))
            {
                RotateOpening(encounters, recent);
            }
            else
            {
                recent = new Dictionary<ModelId, int>();
                historyByMap.Add(act.Id, recent);
            }

            for (var position = 0; position < Math.Min(OpeningCount, encounters.Count); position++)
                recent[encounters[position].Id] = index * OpeningCount + position;
        }
    }

    private static void RotateOpening(List<EncounterModel> encounters, IReadOnlyDictionary<ModelId, int> recent)
    {
        var opening = new HashSet<ModelId>();
        for (var position = 0; position < Math.Min(OpeningCount, encounters.Count); position++)
        {
            var previous = position > 0 ? encounters[position - 1] : null;
            var next = Enumerable.Range(position, encounters.Count - position)
                .OrderBy(index => opening.Contains(encounters[index].Id))
                .ThenBy(index => recent.GetValueOrDefault(encounters[index].Id, -1))
                .ThenBy(index => encounters[index].SharesTagsWith(previous))
                .First();
            var selected = encounters[next];
            if (next != position)
            {
                encounters.RemoveAt(next);
                encounters.Insert(position, selected);
            }
            opening.Add(selected.Id);
        }
    }
}
