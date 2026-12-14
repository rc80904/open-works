using System.IO;
using System.Diagnostics;
using System.Globalization;
using System.Text.RegularExpressions;
using Microsoft.Win32;

namespace Sts2ModLauncher;

internal sealed record SteamInstallation(string SteamExe, string GameDirectory, string[] Libraries, string LastOwner)
{
    internal const string AppId = "2868840";
    private const ulong SteamIdBase = 76561197960265728UL;
    private string SteamDirectory => Path.GetDirectoryName(SteamExe)!;

    public static SteamInstallation Find()
    {
        using var key = Registry.CurrentUser.OpenSubKey(@"Software\Valve\Steam");
        var steamExe = (key?.GetValue("SteamExe") as string)?.Replace('/', Path.DirectorySeparatorChar);
        if (string.IsNullOrWhiteSpace(steamExe) || !File.Exists(steamExe))
            throw new InvalidOperationException("找不到 Steam。请先安装并打开 Steam。");

        var steamDirectory = Path.GetDirectoryName(steamExe)!;
        var libraries = new List<string> { steamDirectory };
        var pathList = Path.Combine(steamDirectory, "steamapps", "libraryfolders.vdf");
        if (File.Exists(pathList))
        {
            foreach (Match match in Regex.Matches(File.ReadAllText(pathList), """(?im)^\s*"path"\s*"([^"\r\n]+)"\s*$"""))
                libraries.Add(match.Groups[1].Value.Replace(@"\\", @"\"));
        }

        var uniqueLibraries = libraries.Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
        foreach (string library in uniqueLibraries)
        {
            string manifest = Path.Combine(library, "steamapps", $"appmanifest_{AppId}.acf");
            if (!File.Exists(manifest))
                continue;

            string content = File.ReadAllText(manifest);
            string installDir = ReadValue(content, "installdir");
            string folder = Path.Combine(library, "steamapps", "common", installDir);
            if (File.Exists(Path.Combine(folder, "SlayTheSpire2.exe")))
                return new SteamInstallation(steamExe, folder, uniqueLibraries, ReadValue(content, "LastOwner"));
        }

        throw new InvalidOperationException("找不到 Steam 版 Slay the Spire 2。请先在 Steam 安装游戏。");
    }

    public string? ActiveAccount()
    {
        using var key = Registry.CurrentUser.OpenSubKey(@"Software\Valve\Steam\ActiveProcess");
        return key?.GetValue("ActiveUser") is int id && id != 0 && IsRunning("steam")
            ? (SteamIdBase + unchecked((uint)id)).ToString(CultureInfo.InvariantCulture)
            : null;
    }

    public string? PreviewAccount()
    {
        string? active = ActiveAccount();
        if (active is not null)
            return active;

        string path = Path.Combine(SteamDirectory, "config", "loginusers.vdf");
        if (File.Exists(path))
        {
            var accounts = Regex.Matches(File.ReadAllText(path), """(?s)"(\d{17})"\s*\{([^{}]*)\}""");
            var latest = accounts.OrderByDescending(match =>
                long.TryParse(ReadValue(match.Groups[2].Value, "timestamp"), out long value) ? value : 0).FirstOrDefault();
            if (latest is not null)
                return latest.Groups[1].Value;
        }

        return ulong.TryParse(LastOwner, out ulong owner) && owner > SteamIdBase ? LastOwner : null;
    }

    public static string SettingsPath(string account) => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "SlayTheSpire2", "steam", account, "settings.save");

    public async Task<string> WaitForAccount()
    {
        string? account = ActiveAccount();
        if (account is not null)
            return account;

        if (!IsRunning("steam"))
            Run("-silent");

        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(25));
        try
        {
            while (account is null)
            {
                await Task.Delay(400, timeout.Token);
                account = ActiveAccount();
            }
            return account;
        }
        catch (OperationCanceledException)
        {
            throw new InvalidOperationException("Steam 尚未登录。请登录后再点一次启动。");
        }
    }

    public void Launch(bool vanilla)
    {
        string[] arguments = vanilla
            ? ["-applaunch", AppId, SteamGameLaunch.AlreadySelected, "--nomods"]
            : ["-applaunch", AppId, SteamGameLaunch.AlreadySelected];
        Run(arguments);
    }

    public static bool GameRunning => IsRunning("SlayTheSpire2");

    private void Run(params string[] arguments)
    {
        var start = new ProcessStartInfo(SteamExe) { WorkingDirectory = SteamDirectory };
        foreach (string argument in arguments)
            start.ArgumentList.Add(argument);

        using var process = Process.Start(start) ?? throw new InvalidOperationException("无法启动 Steam。");
    }

    private static bool IsRunning(string name)
    {
        var processes = Process.GetProcessesByName(name);
        foreach (var process in processes)
            process.Dispose();
        return processes.Length > 0;
    }

    private static string ReadValue(string content, string key) =>
        Regex.Match(content, "(?im)^\\s*\"" + Regex.Escape(key) + "\"\\s*\"([^\"\\r\\n]*)\"\\s*$").Groups[1].Value;
}
