using HarmonyLib;
using MegaCrit.Sts2.Core.Models;
using MegaCrit.Sts2.Core.Random;

namespace UltimateCustomRun;

internal sealed class BossPoolPolicy
{
    private const string ThingsPolicy = "STS2_Things.Hooks.EncounterSelectionPolicy";
    private readonly Func<EncounterModel, bool>? _isAvailable = Bind<Func<EncounterModel, bool>>(ThingsPolicy, "IsAvailable");
    private readonly Func<EncounterModel, string?>? _forcedKey = Bind<Func<EncounterModel, string?>>(ThingsPolicy, "ForcedKey");
    private readonly Func<string, bool>? _isForced = Bind<Func<string, bool>>("STS2_Things.Config.ThingsModConfig", "IsForced");
    private readonly Func<Rng, IEnumerable<EncounterModel>, EncounterModel?>? _chooseBoss =
        Bind<Func<Rng, IEnumerable<EncounterModel>, EncounterModel?>>(ThingsPolicy, "ChooseBoss");
    private readonly Func<AbstractModel, bool>? _preferModBoss =
        AccessTools.TypeByName("GensokyoSpire.Settings.GensokyoSettings")?
            .GetProperty("IsPrioritizeModEncounters")?.GetValue(null) is true
        ? Bind<Func<AbstractModel, bool>>("GensokyoSpire.Patches.PriorityQueuePatch", "IsMod")
        : null;

    internal IEnumerable<EncounterModel> GetPool(ActModel act, bool second)
    {
        IEnumerable<EncounterModel> candidates = act.AllBossEncounters;
        if (act.GetType().FullName == ThingsJourneyBossCompatibility.JourneyActType)
        {
            var method = second ? "GetEnabledRailBossEncounters" : "GetEnabledCorridorBossEncounters";
            // Do not replace a route's native fallback with a boss from the other route.
            candidates = Bind<Func<IReadOnlyList<EncounterModel>>>(act.GetType().FullName!, method)?.Invoke() ?? [];
        }

        var eligible = candidates.Where(boss => _isAvailable?.Invoke(boss) != false).ToArray();
        var forced = eligible.Where(boss => _forcedKey?.Invoke(boss) is { } key && _isForced?.Invoke(key) == true).ToArray();
        return forced.Length == 0 ? eligible : forced;
    }

    internal EncounterModel? Draw(Rng rng, EncounterModel[] options)
    {
        var preferred = _preferModBoss == null ? [] : options.Where(boss => _preferModBoss(boss)).ToArray();
        var pool = preferred.Length == 0 ? options : preferred;
        return _chooseBoss?.Invoke(rng, pool) ?? rng.NextItem(pool);
    }

    private static T? Bind<T>(string typeName, string methodName) where T : Delegate
    {
        var type = AccessTools.TypeByName(typeName);
        var method = type == null ? null : AccessTools.Method(type, methodName);
        return method != null ? AccessTools.MethodDelegate<T>(method) : null;
    }
}
