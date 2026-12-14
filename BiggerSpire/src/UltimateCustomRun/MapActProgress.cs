using Godot;
using HarmonyLib;
using MegaCrit.Sts2.Core.Nodes.Screens.Map;
using MegaCrit.Sts2.Core.Runs;

namespace UltimateCustomRun;

[HarmonyPatch(typeof(NMapScreen), nameof(NMapScreen.SetMap))]
internal static class MapActProgress
{
    private const string NodeName = "BiggerSpireActProgress";

    private static void Postfix(NMapScreen __instance, RunState ____runState)
    {
        var panel = __instance.GetNodeOrNull<PanelContainer>(NodeName);
        if (!ActRotation.IsExtendedStandard(____runState))
        {
            panel?.Hide();
            return;
        }

        panel ??= CreatePanel(__instance);
        panel.GetNode<Label>("ActProgressLabel").Text = Format(____runState.CurrentActIndex, ____runState.Acts.Count);
        panel.Show();
    }

    internal static string Format(int actIndex, int actCount) => $"第 {actIndex + 1} / {actCount} 幕";

    private static PanelContainer CreatePanel(NMapScreen screen)
    {
        var panel = new PanelContainer
        {
            Name = NodeName,
            MouseFilter = Control.MouseFilterEnum.Ignore
        };
        panel.AddThemeStyleboxOverride("panel", new StyleBoxFlat
        {
            BgColor = new Color(0.07f, 0.09f, 0.11f, 0.9f),
            CornerRadiusBottomLeft = 7,
            CornerRadiusBottomRight = 7,
            CornerRadiusTopLeft = 7,
            CornerRadiusTopRight = 7
        });
        var label = new Label
        {
            Name = "ActProgressLabel",
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
            MouseFilter = Control.MouseFilterEnum.Ignore
        };
        label.AddThemeFontOverride("font",
            ResourceLoader.Load<Font>("res://themes/fonts/zhs/source_han_serif_sc_bold_shared.tres"));
        label.AddThemeFontSizeOverride("font_size", 21);
        label.AddThemeColorOverride("font_color", new Color(0.96f, 0.85f, 0.61f));
        panel.AddChild(label);
        screen.AddChild(panel);
        panel.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.CenterTop);
        panel.OffsetLeft = -88;
        panel.OffsetRight = 88;
        panel.OffsetTop = 77;
        panel.OffsetBottom = 113;
        return panel;
    }
}
