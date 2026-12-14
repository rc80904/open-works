using System.Reflection;
using System.Reflection.Emit;
using Godot;
using HarmonyLib;
using MegaCrit.Sts2.Core.Helpers;
using MegaCrit.Sts2.Core.Modding;
using MegaCrit.Sts2.Core.Models;
using MegaCrit.Sts2.Core.Random;
using MegaCrit.Sts2.Core.Runs;
using MegaCrit.Sts2.Core.Saves;
using MegaCrit.Sts2.Core.Unlocks;

namespace UltimateCustomRun;

internal static class QuickRestartCompatibility
{
    private const string ModId = "QuickSlAndRerollStart";

    internal static void Initialize()
    {
        if (!TryPatch()) ModManager.OnModDetected += OnModDetected;
    }

    private static void OnModDetected(Mod mod)
    {
        if (mod.manifest?.id == ModId && mod.state == ModLoadState.Loaded && TryPatch())
            ModManager.OnModDetected -= OnModDetected;
    }

    private static bool TryPatch()
    {
        var service = AccessTools.TypeByName("QuickSlAndRerollStart.QuickRestartService");
        if (service == null) return false;

        var harmony = new Harmony(ModEntry.HarmonyId);
        var single = AccessTools.Method(service, "BuildActsForRestart", [typeof(string)]);
        if (single?.ReturnType == typeof(List<ActModel>))
            harmony.Patch(single, postfix: new HarmonyMethod(typeof(QuickRestartCompatibility), nameof(RestoreSingleplayerRoute)));
        else
            GD.PushWarning("[UltimateCustomRun] 找不到快速 SL 的单人重开接口。");

        var coordinator = AccessTools.TypeByName("QuickSlAndRerollStart.MpSl.MpSlCoordinator");
        var operation = coordinator?.GetNestedType("MpSlOperation", BindingFlags.NonPublic);
        var freeze = operation == null ? null : AccessTools.Method(coordinator, "FreezeRestartSpec", [operation]);
        if (freeze != null && AccessTools.Field(operation, "OldState")?.FieldType == typeof(RunState))
            harmony.Patch(freeze, transpiler: new HarmonyMethod(typeof(QuickRestartCompatibility), nameof(ExtendMultiplayerRestart)));

        var spec = AccessTools.TypeByName("QuickSlAndRerollStart.MpSl.MpRestartSpec");
        var decode = spec == null ? null : AccessTools.Method(spec, "Decode", [typeof(byte[])]);
        if (decode != null)
            harmony.Patch(decode, transpiler: new HarmonyMethod(typeof(QuickRestartCompatibility), nameof(AllowEpicRestartPayload)));

        return true;
    }

    private static bool IsExtendedRestart(RunState? run) =>
        run != null && !run.IsCustomGame && ActRotation.IsExtendedStandard(run);

    internal static List<ActModel> BuildRoute(RunState? run, List<ActModel> acts, string seed, UnlockState unlocks)
    {
        if (!IsExtendedRestart(run)) return acts;
        if (string.Equals(run!.Rng.StringSeed, seed, StringComparison.OrdinalIgnoreCase))
            return run.Acts.Select(act => act.CanonicalInstance).ToList();

        ActRotation.Extend(acts, run.Acts.Count, ModelDb.ActsByIndex, unlocks, StringHelper.GetDeterministicHashCode(seed));
        return acts;
    }

    private static void RestoreSingleplayerRoute(string __0, ref List<ActModel> __result)
    {
        var run = RunManager.Instance.DebugOnlyGetState();
        if (!IsExtendedRestart(run)) return;

        __result = BuildRoute(run, __result, __0, SaveManager.Instance.GenerateUnlockStateFromProgress());
    }

    private static IEnumerable<CodeInstruction> ExtendMultiplayerRestart(IEnumerable<CodeInstruction> instructions,
        MethodBase original)
    {
        var code = instructions.ToList();
        var getActs = AccessTools.Method(typeof(ActModel), nameof(ActModel.GetRandomList));
        var index = code.FindIndex(instruction => instruction.Calls(getActs));
        if (index < 0)
        {
            GD.PushWarning("[UltimateCustomRun] 找不到快速 SL 的多人换种抽取接口。");
            return code;
        }

        // Extend the host's list before Quick SL freezes and encodes its restart payload.
        var oldState = AccessTools.Field(original.GetParameters()[0].ParameterType, "OldState");
        var loadOperation = new CodeInstruction(OpCodes.Ldarg_1);
        loadOperation.labels.AddRange(code[index].labels);
        loadOperation.blocks.AddRange(code[index].blocks);
        code[index] = new CodeInstruction(OpCodes.Call,
            AccessTools.Method(typeof(QuickRestartCompatibility), nameof(RollMultiplayerRoute)));
        code.InsertRange(index, [loadOperation, new CodeInstruction(OpCodes.Ldfld, oldState)]);
        return code;
    }

    private static IEnumerable<ActModel> RollMultiplayerRoute(Rng rng, UnlockState unlocks, bool isMultiplayer,
        RunState? oldState)
    {
        var rolled = ActModel.GetRandomList(rng, unlocks, isMultiplayer);
        var run = oldState ?? RunManager.Instance.DebugOnlyGetState();
        if (!IsExtendedRestart(run)) return rolled;

        var acts = rolled.ToList();
        // The native act selector receives a salted RNG. Clone it for an independent rotation seed.
        var rotationSeed = new Rng(rng.ToSerializable()).NextUnsignedLong();
        ActRotation.Extend(acts, run!.Acts.Count, ModelDb.ActsByIndex, unlocks, rotationSeed);
        return acts;
    }

    private static IEnumerable<CodeInstruction> AllowEpicRestartPayload(IEnumerable<CodeInstruction> instructions)
    {
        var code = instructions.ToList();
        var message = code.FindIndex(instruction => instruction.LoadsConstant("restart spec act count "));
        if (message < 2 || !code[message - 2].LoadsConstant(8) ||
            (code[message - 1].opcode != OpCodes.Ble && code[message - 1].opcode != OpCodes.Ble_S))
        {
            GD.PushWarning("[UltimateCustomRun] 找不到快速 SL 的多人重开幕数上限。");
            return code;
        }

        // Only change the act-list bound. The player-count and payload limits still apply.
        code[message - 2].opcode = OpCodes.Ldc_I4_S;
        code[message - 2].operand = (sbyte)ActRotation.Epic;
        return code;
    }
}
