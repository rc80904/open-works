
using System.Reflection.Emit;
using HarmonyLib;
using MegaCrit.Sts2.Core.Models;
using MegaCrit.Sts2.Core.Nodes.RestSite;
using MegaCrit.Sts2.Core.Rooms;
using MegaCrit.Sts2.Core.Runs;

namespace UltimateCustomRun;

internal static class VanillaActIndex
{
    internal static int ForCurrentAct(IRunState run) => ForAct(run, run.CurrentActIndex);

    internal static int ForAct(IRunState run, int index)
    {
        if (index >= ActRotation.Default && index < run.Acts.Count &&
            run.Acts.Count is ActRotation.Long or ActRotation.Epic)
        {
            return run.Acts[index].Index;
        }
        return index;
    }
}

[HarmonyPatch(typeof(RunManager), "CreateRoom")]
internal static class TreasureRoomActPatch
{
    private static IEnumerable<CodeInstruction> Transpiler(IEnumerable<CodeInstruction> instructions)
    {
        var code = instructions.ToList();
        var constructor = AccessTools.Constructor(typeof(TreasureRoom), [typeof(int)]);
        var currentIndex = AccessTools.PropertyGetter(typeof(RunState), nameof(RunState.CurrentActIndex));

        for (var index = 1; index < code.Count; index++)
        {
            if (code[index].opcode != OpCodes.Newobj || !Equals(code[index].operand, constructor) ||
                !code[index - 1].Calls(currentIndex)) continue;

            // Only substitute the argument to the native constructor's three-act validation.
            code[index - 1].opcode = OpCodes.Call;
            code[index - 1].operand = AccessTools.Method(typeof(VanillaActIndex), nameof(VanillaActIndex.ForCurrentAct));
            return code;
        }

        throw new InvalidOperationException("Could not find the game's treasure room act argument.");
    }
}

[HarmonyPatch(typeof(NRestSiteCharacter), nameof(NRestSiteCharacter._Ready))]
internal static class RestSiteActPatch
{
    private static IEnumerable<CodeInstruction> Transpiler(IEnumerable<CodeInstruction> instructions)
    {
        var code = instructions.ToList();
        var getter = AccessTools.PropertyGetter(typeof(IRunState), nameof(IRunState.CurrentActIndex));
        var index = code.Single(instruction => instruction.Calls(getter));
        index.opcode = OpCodes.Call;
        index.operand = AccessTools.Method(typeof(VanillaActIndex), nameof(VanillaActIndex.ForCurrentAct));
        return code;
    }
}

[HarmonyPatch(typeof(MultiplayerScalingModel), nameof(MultiplayerScalingModel.GetMultiplayerScaling))]
internal static class MultiplayerScalingActPatch
{
    private static void Prefix(ref int __1)
    {
        if (__1 >= ActRotation.Default && RunManager.Instance.DebugOnlyGetState() is { } run)
            __1 = VanillaActIndex.ForAct(run, __1);
    }
}
