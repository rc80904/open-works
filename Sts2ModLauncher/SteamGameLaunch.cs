using System.IO;
using System.Diagnostics;

namespace Sts2ModLauncher;

internal sealed record SteamGameLaunch(string Executable, string[] Arguments, bool SelectionApplied)
{
    internal const string FromSteam = "--from-steam";
    internal const string AlreadySelected = "--sts2-selection-applied";

    public static SteamGameLaunch Parse(SteamInstallation steam, string[] args)
    {
        if (args.Length < 2)
            throw new InvalidOperationException("Steam 未传入游戏启动命令。请检查启动选项里的 %command%。");

        string command = Path.GetFullPath(args[1], steam.GameDirectory);
        string executable = Path.Combine(steam.GameDirectory, "SlayTheSpire2.exe");
        string[] launchArgs = Path.GetFileName(command).ToLowerInvariant() switch
        {
            "slaythespire2.exe" => [],
            "launch_vulkan.bat" => ["--rendering-driver", "vulkan"],
            "launch_d3d12.bat" => ["--rendering-driver", "d3d12"],
            "launch_opengl.bat" => ["--rendering-driver", "opengl3"],
            _ => throw new InvalidOperationException("无法识别 Steam 提供的杀戮尖塔 2 启动命令。")
        };
        if (!string.Equals(Path.GetDirectoryName(command), steam.GameDirectory, StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException("Steam 提供的启动命令不在杀戮尖塔 2 安装目录。");

        var forwarded = args.Skip(2).Where(value => value != AlreadySelected);
        return new SteamGameLaunch(executable, [.. launchArgs, .. forwarded],
            args.Skip(2).Contains(AlreadySelected, StringComparer.Ordinal));
    }

    public Process Start(bool vanilla)
    {
        var start = new ProcessStartInfo(Executable) { WorkingDirectory = Path.GetDirectoryName(Executable)! };
        foreach (string argument in Arguments)
            start.ArgumentList.Add(argument);
        if (vanilla && !Arguments.Contains("--nomods", StringComparer.Ordinal))
            start.ArgumentList.Add("--nomods");

        return Process.Start(start) ?? throw new InvalidOperationException("无法启动杀戮尖塔 2。");
    }
}
