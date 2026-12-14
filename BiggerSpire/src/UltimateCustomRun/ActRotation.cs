
using System.Runtime.CompilerServices;
using Godot;
using HarmonyLib;
using MegaCrit.Sts2.Core.Extensions;
using MegaCrit.Sts2.Core.Unlocks;
using MegaCrit.Sts2.Core.Helpers;
using MegaCrit.Sts2.Core.Models;
using MegaCrit.Sts2.Core.Multiplayer.Game;
using MegaCrit.Sts2.Core.Multiplayer.Game.Lobby;
using MegaCrit.Sts2.Core.Nodes.Screens.CharacterSelect;
using MegaCrit.Sts2.Core.Random;
using MegaCrit.Sts2.Core.Runs;
using MegaCrit.Sts2.Core.Saves.Runs;

namespace UltimateCustomRun;

// Transport the host's choice in the native lobby start packet. It is removed before creating the run.
public sealed class RunLengthSelection : ModifierModel
{
    protected override string IconPath => ImageHelper.GetImagePath("packed/modifiers/specialized.png");

    [SavedProperty]
    public int ActCount { get; set; } = ActRotation.Default;
}

internal static class ActRotation
{
    internal const int Default = 3;
    internal const int Long = 6;
    internal const int Epic = 9;

    internal static bool IsExtendedStandard(IRunState run) =>
        run.GameMode == GameMode.Standard && run.Acts.Count is Long or Epic;

    internal static void Extend(List<ActModel> acts, int target, IReadOnlyList<IReadOnlyList<ActModel>> pools,
        UnlockState unlocks, ulong seed)
    {
        if (target is not (Long or Epic) || !IsTrio(acts)) return;

        var alternatives = new Queue<ActModel>[Default];
        for (var slot = 0; slot < Default; slot++)
        {
            var first = acts[slot];
            var rng = new Rng(seed, $"ultimate_custom_run_acts_slot_{slot}");
            var eligible = pools[slot]
                .Where(act => act.Index == slot && act.Id != first.Id && act.IsUnlocked(unlocks) && IsEnabled(act))
                .DistinctBy(act => act.Id)
                .OrderBy(act => act.Id)
                .ToList();
            eligible.UnstableShuffle(rng);
            alternatives[slot] = new Queue<ActModel>(eligible);
        }

        while (acts.Count < target)
        {
            var slot = acts.Count % Default;
            acts.Add(alternatives[slot].TryDequeue(out var alternate) ? alternate : acts[slot]);
        }
    }

    private static bool IsEnabled(ActModel act)
    {
        // STS2 Things exposes its act toggles separately from ActModel.IsUnlocked.
        var type = act.GetType();
        var property = type.FullName switch
        {
            "STS2_Things.Acts.ThingsDepths" => "IsActDepthsEnabled",
            "STS2_Things.Acts.ThingsJourney" => "IsActJourneyEnabled",
            _ => null
        };
        if (property is null) return true;

        var config = type.Assembly.GetType("STS2_Things.Config.ThingsModConfig");
        return config?.GetProperty(property)?.GetValue(null) is not false;
    }

    private static bool IsTrio(IReadOnlyList<ActModel> acts) =>
        acts.Count == Default && acts[0].Index == 0 && acts[1].Index == 1 && acts[2].Index == 2;
}

[HarmonyPatch(typeof(StartRunLobby), "BeginRunForAllPlayers")]
internal static class SendRunLengthPatch
{
    private static void Prefix(StartRunLobby __instance, ref List<ModifierModel> __1)
    {
        if (__instance.LobbyListener is not NCharacterSelectScreen screen) return;
        var count = CharacterSelectLengthPatch.GetChoice(screen);
        if (count == ActRotation.Default) return;

        var selection = (RunLengthSelection)ModelDb.Modifier<RunLengthSelection>().ToMutable();
        selection.ActCount = count;
        __1 = [.. __1, selection];
    }
}

[HarmonyPatch(typeof(NCharacterSelectScreen), nameof(NCharacterSelectScreen.BeginRun))]
internal static class ApplyRunLengthPatch
{
    private static readonly Func<StartRunLobby, UnlockState> GetUnlocks =
        AccessTools.MethodDelegate<Func<StartRunLobby, UnlockState>>(
            AccessTools.Method(typeof(StartRunLobby), "GetUnlockState"));

    private static void Prefix(NCharacterSelectScreen __instance, string __0, List<ActModel> __1,
        ref IReadOnlyList<ModifierModel> __2)
    {
        if (__2.OfType<RunLengthSelection>().FirstOrDefault() is not { } selection) return;
        __2 = __2.Where(modifier => modifier is not RunLengthSelection).ToArray();

        var seed = StringHelper.GetDeterministicHashCode(__0);
        ActRotation.Extend(__1, selection.ActCount, ModelDb.ActsByIndex, GetUnlocks(__instance.Lobby), seed);

        GD.Print($"[UltimateCustomRun] 已选择 {selection.ActCount} 幕，实际路线共 {__1.Count} 幕。");
    }
}

[HarmonyPatch(typeof(NCharacterSelectScreen), "AfterInitialized")]
internal static class CharacterSelectLengthPatch
{
    private sealed class Selection
    {
        internal int Count = ActRotation.Default;
    }

    private static readonly ConditionalWeakTable<NCharacterSelectScreen, Selection> Selections = new();

    internal static int GetChoice(NCharacterSelectScreen screen) =>
        Selections.TryGetValue(screen, out var choice) ? choice.Count : ActRotation.Default;

    private static void Postfix(NCharacterSelectScreen __instance)
    {
        const string panelName = "BiggerSpireActCount";
        var oldPanel = __instance.GetNodeOrNull<Control>(panelName);
        if (oldPanel != null)
        {
            __instance.RemoveChild(oldPanel);
            oldPanel.QueueFree();
        }
        Selections.Remove(__instance);

        var choice = Selections.GetOrCreateValue(__instance);
        var panel = new PanelContainer { Name = panelName, MouseFilter = Control.MouseFilterEnum.Ignore };
        panel.AddThemeStyleboxOverride("panel", new StyleBoxFlat
        {
            BgColor = new Color(0.07f, 0.09f, 0.1f, 0.9f),
            BorderColor = new Color(0.75f, 0.63f, 0.36f, 0.85f),
            BorderWidthBottom = 1,
            CornerRadiusTopLeft = 8,
            CornerRadiusTopRight = 8,
            CornerRadiusBottomLeft = 8,
            CornerRadiusBottomRight = 8,
            ContentMarginLeft = 12,
            ContentMarginRight = 12,
            ContentMarginTop = 9,
            ContentMarginBottom = 9
        });
        var row = new HBoxContainer { MouseFilter = Control.MouseFilterEnum.Ignore };
        row.AddThemeConstantOverride("separation", 9);
        panel.AddChild(row);

        var font = ResourceLoader.Load<Font>("res://themes/fonts/zhs/source_han_serif_sc_bold_shared.tres");
        var title = new Label { Text = "冒险长度", VerticalAlignment = VerticalAlignment.Center };
        title.AddThemeFontOverride("font", font);
        title.AddThemeFontSizeOverride("font_size", 22);
        title.AddThemeColorOverride("font_color", new Color(0.96f, 0.8f, 0.46f));
        row.AddChild(title);

        if (__instance.Lobby.NetService.Type == NetGameType.Client)
        {
            title.Text = "冒险长度由房主选择";
        }
        else
        {
            choice.Count = RunLengthPreference.Load();
            var group = new ButtonGroup();
            foreach (var (text, count) in new[] { ("默认 · 3 幕", ActRotation.Default), ("长 · 6 幕", ActRotation.Long), ("史诗 · 9 幕", ActRotation.Epic) })
            {
                var button = new Button
                {
                    Text = text,
                    ToggleMode = true,
                    ButtonGroup = group,
                    ButtonPressed = count == choice.Count,
                    CustomMinimumSize = new Vector2(106, 40)
                };
                button.AddThemeFontOverride("font", font);
                button.AddThemeFontSizeOverride("font_size", 20);
                button.Pressed += () =>
                {
                    if (choice.Count == count) return;
                    choice.Count = count;
                    RunLengthPreference.Save(count);
                };
                row.AddChild(button);
            }
        }

        __instance.AddChild(panel);
        panel.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.TopRight);
        panel.GrowHorizontal = Control.GrowDirection.Begin;
        panel.OffsetRight = -50;
        panel.OffsetLeft = -490;
        panel.OffsetTop = 150;
        panel.OffsetBottom = 214;
    }
}
