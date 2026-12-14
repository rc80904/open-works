using System.Reflection;
using HarmonyLib;
using MegaCrit.Sts2.Core.Models.Relics;

namespace UltimateCustomRun;

[HarmonyPatch]
internal static class FurCoatActPatch
{
    private static IEnumerable<MethodBase> TargetMethods()
    {
        yield return AccessTools.Method(typeof(FurCoat), nameof(FurCoat.BeforeCombatStart));
        yield return AccessTools.Method(typeof(FurCoat), nameof(FurCoat.AfterCreatureAddedToCombat));
    }

    private static bool Prefix(FurCoat __instance, ref Task __result)
    {
        // Map coordinates are reused between acts. The saved mark belongs to its original absolute act.
        if (__instance.Owner.RunState.CurrentActIndex == __instance.FurCoatActIndex) return true;

        __result = Task.CompletedTask;
        return false;
    }
}
