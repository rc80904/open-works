using System.Globalization;
using Godot;

namespace UltimateCustomRun;

internal static class RunLengthPreference
{
    private const string PreferenceFile = "user://UltimateCustomRun.act-count.txt";

    internal static int Load()
    {
        try
        {
            var path = ProjectSettings.GlobalizePath(PreferenceFile);
            if (File.Exists(path) && int.TryParse(File.ReadAllText(path), CultureInfo.InvariantCulture, out var count) &&
                count is ActRotation.Default or ActRotation.Long or ActRotation.Epic)
                return count;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            GD.PushWarning($"[UltimateCustomRun] 读取冒险长度失败。{error.Message}");
        }
        return ActRotation.Default;
    }

    internal static void Save(int count)
    {
        try
        {
            var path = ProjectSettings.GlobalizePath(PreferenceFile);
            var temporaryPath = path + ".tmp";
            File.WriteAllText(temporaryPath, count.ToString(CultureInfo.InvariantCulture));
            File.Move(temporaryPath, path, overwrite: true);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            GD.PushWarning($"[UltimateCustomRun] 保存冒险长度失败。{error.Message}");
        }
    }
}
