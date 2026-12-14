using System.Diagnostics;
using System.Security.Cryptography;
using System.Text.RegularExpressions;

namespace Sts2Archive;

internal record Profile(string Key, string Label, string? Account);
internal record LocatedRun(string Path, Profile Profile, bool Archived);
internal record TransferItem(string Source, string Destination);
internal record TransferResult(int Moved, int Identical, List<string> Errors);

internal sealed class Storage(string saveRoot, string? archiveRoot, Func<bool>? running = null)
{
    internal static readonly string GameRoot = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "SlayTheSpire2");
    private static readonly Regex ProfileId = new(@"^profile[1-9][0-9]*$", RegexOptions.IgnoreCase);
    private static readonly Regex AccountId = new(@"^[0-9]+$");
    private readonly string _saveRoot = Path.GetFullPath(saveRoot);
    private readonly string? _archiveRoot = archiveRoot is null ? null : Path.Combine(Path.GetFullPath(archiveRoot), "STS2-RunHistory");

    public static bool IsGameRunning()
    {
        foreach (var process in Process.GetProcessesByName("SlayTheSpire2"))
        {
            process.Dispose();
            return true;
        }
        return false;
    }

    public static bool IsFileError(Exception error) => error is IOException or
        UnauthorizedAccessException or System.Security.SecurityException;

    private static bool IsWithin(string candidate, string parent)
    {
        var path = Path.TrimEndingDirectorySeparator(Path.GetFullPath(candidate));
        var root = Path.TrimEndingDirectorySeparator(Path.GetFullPath(parent));
        return path.Equals(root, StringComparison.OrdinalIgnoreCase) ||
            path.StartsWith(Path.EndsInDirectorySeparator(root) ? root : root + Path.DirectorySeparatorChar,
                StringComparison.OrdinalIgnoreCase);
    }

    private static void RejectLinks(string path)
    {
        for (var current = Path.GetFullPath(path); current is not null; current = Path.GetDirectoryName(current))
        {
            try
            {
                if ((File.GetAttributes(current) & FileAttributes.ReparsePoint) != 0)
                    throw new IOException($"路径包含链接或重解析点：{current}");
            }
            catch (FileNotFoundException) { }
            catch (DirectoryNotFoundException) { }
        }
    }

    private static DirectoryInfo[] Directories(string path)
    {
        if (!Directory.Exists(path)) return [];
        return new DirectoryInfo(path).EnumerateDirectories()
            .Where(d => !d.Attributes.HasFlag(FileAttributes.ReparsePoint)).ToArray();
    }

    private static IEnumerable<Profile> Discover(string root)
    {
        foreach (var p in DiscoverMode(root, "default", null))
            yield return p;
        foreach (var account in Directories(Path.Combine(root, "steam")).Where(d => AccountId.IsMatch(d.Name)))
            foreach (var p in DiscoverMode(root, Path.Combine("steam", account.Name), account.Name))
                yield return p;
    }

    private static IEnumerable<Profile> DiscoverMode(string root, string accountKey, string? account)
    {
        foreach (var modded in new[] { true, false })
        {
            string branch = modded ? Path.Combine(accountKey, "modded") : accountKey;
            foreach (var folder in Directories(Path.Combine(root, branch)).Where(p => ProfileId.IsMatch(p.Name)))
            {
                string key = Path.Combine(branch, folder.Name);
                string history = HistoryPath(root, key);
                if (!Directory.Exists(history)) continue;
                RejectLinks(history);
                string owner = account is null ? "本地" : $"Steam …{account[^Math.Min(4, account.Length)..]}";
                yield return new Profile(key, $"{(modded ? "模组" : "原版")} · 档位 {folder.Name[7..]} · {owner}", account);
            }
        }
    }

    private static string HistoryPath(string root, string key) => Path.Combine(root, key, "saves", "history");

    public Profile[] Profiles() => Discover(_saveRoot)
        .Concat(_archiveRoot is null ? [] : Discover(_archiveRoot))
        .DistinctBy(profile => profile.Key, StringComparer.OrdinalIgnoreCase)
        .OrderByDescending(profile => profile.Key.Contains("\\modded\\", StringComparison.OrdinalIgnoreCase))
        .ThenBy(profile => profile.Key, StringComparer.OrdinalIgnoreCase).ToArray();

    private static FileInfo[] HistoryFiles(string path)
    {
        if (!Directory.Exists(path)) return [];
        RejectLinks(path);
        return new DirectoryInfo(path).EnumerateFiles("*.run")
            .Where(file => file.Extension.Equals(".run", StringComparison.OrdinalIgnoreCase) &&
                (file.Attributes & FileAttributes.ReparsePoint) == 0).ToArray();
    }

    public IEnumerable<LocatedRun> Runs(IEnumerable<Profile> profiles)
    {
        foreach (var profile in profiles)
        {
            foreach (var file in HistoryFiles(HistoryPath(_saveRoot, profile.Key)))
                yield return new LocatedRun(file.FullName, profile, false);
            if (_archiveRoot is null) continue;
            foreach (var file in HistoryFiles(HistoryPath(_archiveRoot, profile.Key)))
                yield return new LocatedRun(file.FullName, profile, true);
        }
    }

    private string CheckedArchive()
    {
        if (_archiveRoot is null) throw new IOException("请先选择归档目录。");
        if (IsWithin(_archiveRoot, _saveRoot) ||
            IsWithin(_saveRoot, _archiveRoot))
            throw new IOException("请选择游戏存档目录之外的独立目录。");
        RejectLinks(_archiveRoot);
        return _archiveRoot;
    }

    public TransferItem[] Plan(Profile[] profiles, bool restore, int keep)
    {
        var archive = CheckedArchive();
        var from = restore ? archive : _saveRoot;
        var to = restore ? _saveRoot : archive;
        return profiles.SelectMany(profile =>
        {
            var source = HistoryPath(from, profile.Key);
            var target = HistoryPath(to, profile.Key);
            RejectLinks(target);
            return HistoryFiles(source)
                .OrderByDescending(file => long.TryParse(Path.GetFileNameWithoutExtension(file.Name), out var timestamp)
                    ? timestamp : new DateTimeOffset(file.LastWriteTimeUtc).ToUnixTimeSeconds())
                .ThenBy(file => file.Name, StringComparer.OrdinalIgnoreCase).Skip(restore ? 0 : keep)
                .Select(file => new TransferItem(file.FullName, Path.Combine(target, file.Name)));
        }).ToArray();
    }

    public TransferResult Execute(TransferItem[] items, IProgress<string>? progress = null)
    {
        int moved = 0, identical = 0;
        var errors = new List<string>();
        var gameRunning = running ?? IsGameRunning;
        for (var index = 0; index < items.Length; index++)
        {
            if ((index % 8 == 0 || index == items.Length - 1) && gameRunning())
            {
                errors.Add($"检测到游戏正在运行，已停止。还有 {items.Length - index} 个文件待处理。");
                break;
            }

            var item = items[index];
            try
            {
                if (Transfer(item)) identical++;
                else moved++;
            }
            catch (Exception error) when (IsFileError(error))
            {
                errors.Add($"{Path.GetFileName(item.Source)} · {error.Message}");
            }
            if (index % 10 == 0 || index == items.Length - 1)
                progress?.Report($"正在处理 {index + 1:N0} / {items.Length:N0}");
        }
        return new TransferResult(moved, identical, errors);
    }

    private static bool Transfer(TransferItem item)
    {
        RejectLinks(item.Source);
        RejectLinks(item.Destination);
        string parent = Path.GetDirectoryName(item.Destination)!;
        Directory.CreateDirectory(parent);

        string temporary = Path.Combine(parent, $".{Guid.NewGuid():N}.partial");
        bool alreadyThere;
        DateTime sourceTime;
        try
        {
            using (var source = File.Open(item.Source, FileMode.Open, FileAccess.Read, FileShare.Read))
            {
                sourceTime = File.GetLastWriteTimeUtc(item.Source);
                byte[] expected = SHA256.HashData(source);
                alreadyThere = File.Exists(item.Destination);
                if (!alreadyThere)
                {
                    source.Position = 0;
                    using (var output = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                    {
                        source.CopyTo(output);
                        output.Flush(flushToDisk: true);
                    }
                    CheckHash(temporary, expected);
                    File.SetLastWriteTimeUtc(temporary, sourceTime);
                    File.Move(temporary, item.Destination);
                }
                // Hold the verified destination open so it cannot disappear while the source is removed.
                using var destination = File.Open(item.Destination, FileMode.Open, FileAccess.Read, FileShare.Read);
                if (!SHA256.HashData(destination).AsSpan().SequenceEqual(expected))
                    throw new IOException("目标有同名但不同内容的战绩，源文件已保留。");
                source.Close();
                if (File.GetLastWriteTimeUtc(item.Source) != sourceTime)
                    throw new IOException("源战绩在操作期间发生变化，已保留。");
                File.Delete(item.Source);
            }
            return alreadyThere;
        }
        finally
        {
            try { if (File.Exists(temporary)) File.Delete(temporary); }
            catch (Exception error) when (IsFileError(error)) { }
        }
    }

    private static void CheckHash(string file, byte[] expected)
    {
        using var stream = File.OpenRead(file);
        if (!SHA256.HashData(stream).AsSpan().SequenceEqual(expected))
            throw new IOException("复制后的完整性校验失败，源文件已保留。");
    }
}