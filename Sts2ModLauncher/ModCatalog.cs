using System.IO;
using System.ComponentModel;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace Sts2ModLauncher;

internal sealed record ModEntry(string Id, string Name, string Description, string Source, string[] Dependencies);

internal sealed class ModChoice : INotifyPropertyChanged
{
    private bool isChecked;

    public ModChoice(IGrouping<string, ModEntry> entries, GameSettings? settings)
    {
        Id = entries.Key;
        Label = entries.First().Name;
        Description = entries.Select(mod => mod.Description).FirstOrDefault(description => description.Length > 0) ?? "";
        DescriptionPreview = Regex.Replace(Description, @"\s+", " ");
        Sources = entries.Select(mod => mod.Source).Distinct().ToArray();
        HasWorkshopSource = Sources.Contains("steam_workshop", StringComparer.Ordinal);
        HasLocalSource = Sources.Contains("mods_directory", StringComparer.Ordinal);
        SourceLabel = HasBothSources ? "本地 + 创意工坊" : HasWorkshopSource ? "创意工坊" : "本地";
        Dependencies = entries.SelectMany(mod => mod.Dependencies).Distinct().ToArray();
        InitiallyChecked = settings is { Enabled: true } && entries.Any(mod => settings.IsEnabled(mod.Id, mod.Source));
        isChecked = InitiallyChecked;
    }

    public event PropertyChangedEventHandler? PropertyChanged;

    public string Id { get; }
    public string Label { get; }
    public string Description { get; }
    public string DescriptionPreview { get; }
    public string DetailDescription => Description.Length == 0 ? "此 Mod 的清单没有提供描述。" : Description;
    public string[] Sources { get; }
    public string[] Dependencies { get; }
    public bool HasDependencies => Dependencies.Length > 0;
    public bool HasLocalSource { get; }
    public bool HasWorkshopSource { get; }
    public bool HasBothSources => HasLocalSource && HasWorkshopSource;
    public bool IsWorkshopOnly => HasWorkshopSource && !HasLocalSource;
    public string SourceLabel { get; }
    public string ShortSourceLabel => HasBothSources ? "双来源" : SourceLabel;
    public bool InitiallyChecked { get; }

    public bool Checked
    {
        get => isChecked;
        set
        {
            if (isChecked == value)
                return;
            isChecked = value;
            PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(nameof(Checked)));
        }
    }
}

internal static class ModCatalog
{
    public static List<ModChoice> Scan(SteamInstallation steam, GameSettings? settings)
    {
        var entries = new List<ModEntry>();
        ReadDirectory(Path.Combine(steam.GameDirectory, "mods"), "mods_directory", entries);
        ReadDirectory(Path.Combine(steam.GameDirectory, "mods_STEAMTEST"), "steam_workshop", entries);
        foreach (string library in steam.Libraries)
            ReadDirectory(Path.Combine(library, "steamapps", "workshop", "content", SteamInstallation.AppId),
                "steam_workshop", entries);

        return entries.GroupBy(mod => mod.Id).Select(group => new ModChoice(group, settings))
            .OrderBy(mod => mod.Label, StringComparer.CurrentCultureIgnoreCase)
            .ThenBy(mod => mod.Id, StringComparer.Ordinal).ToList();
    }

    private static void ReadDirectory(string directory, string source, List<ModEntry> entries)
    {
        if (!Directory.Exists(directory))
            return;

        var options = new EnumerationOptions
        {
            RecurseSubdirectories = true,
            IgnoreInaccessible = true,
            AttributesToSkip = FileAttributes.ReparsePoint,
            MatchCasing = MatchCasing.CaseSensitive
        };

        foreach (string file in Directory.EnumerateFiles(directory, "*.json", options))
        {
            try
            {
                using var stream = File.OpenRead(file);
                if (stream.Length > 1024 * 1024)
                    continue;

                using var document = JsonDocument.Parse(stream);
                var manifest = document.RootElement;
                string? id = ReadString(manifest, "id");
                if (string.IsNullOrWhiteSpace(id))
                    continue;

                string? name = ReadString(manifest, "name");
                string description = ReadString(manifest, "description")?.Trim() ?? "";
                string[] dependencies = [];
                if (manifest.TryGetProperty("dependencies", out var list) && list.ValueKind == JsonValueKind.Array)
                {
                    dependencies = list.EnumerateArray()
                        .Select(value => value.ValueKind == JsonValueKind.String ? value.GetString() : ReadString(value, "id"))
                        .OfType<string>().Where(value => !string.IsNullOrWhiteSpace(value)).ToArray();
                }

                entries.Add(new ModEntry(id, string.IsNullOrWhiteSpace(name) ? id : name, description, source, dependencies));
            }
            catch (Exception error) when (error is JsonException or IOException or UnauthorizedAccessException)
            {
                // The game's loader also skips unreadable or invalid manifests.
            }
        }
    }

    private static string? ReadString(JsonElement item, string key) =>
        item.ValueKind == JsonValueKind.Object && item.TryGetProperty(key, out var value)
            && value.ValueKind == JsonValueKind.String ? value.GetString() : null;
}

internal sealed class GameSettings
{
    private readonly string path;
    private readonly string original;
    private readonly JsonObject root;

    private GameSettings(string path, string original, JsonObject root)
    {
        this.path = path;
        this.original = original;
        this.root = root;
    }

    public bool Enabled => root["mod_settings"]?["mods_enabled"]?.GetValue<bool>() == true;

    public bool IsEnabled(string id, string source)
    {
        var entries = root["mod_settings"]?["mod_list"] as JsonArray;
        return entries is null || !Matching(entries, id, source)
            .Any(entry => entry["is_enabled"]?.GetValue<bool>() == false);
    }

    public static GameSettings? Read(string path)
    {
        if (!File.Exists(path))
            return null;

        string original = File.ReadAllText(path);
        var root = JsonNode.Parse(original) as JsonObject
            ?? throw new InvalidDataException("游戏设置不是有效的 JSON 对象。");
        return new GameSettings(path, original, root);
    }

    public bool Save(IReadOnlyList<ModChoice> choices)
    {
        bool wasEnabled = Enabled;
        if (!choices.Any(choice => choice.Checked != choice.InitiallyChecked))
            return false;

        if (!string.Equals(File.ReadAllText(path), original, StringComparison.Ordinal))
            throw new IOException("游戏设置在打开窗口后有更新。请点「重新扫描」，再确认勾选。");

        var newRoot = (JsonObject)root.DeepClone();
        var modSettings = (JsonObject)(newRoot["mod_settings"] ??= new JsonObject());
        var entries = (JsonArray)(modSettings["mod_list"] ??= new JsonArray());
        if (!wasEnabled)
            modSettings["mods_enabled"] = true;

        // Keep the game's existing order, entries for uninstalled mods and unrelated settings.
        foreach (var choice in choices.Where(choice => !wasEnabled || choice.Checked != choice.InitiallyChecked))
        {
            foreach (string source in choice.Sources)
            {
                var matches = Matching(entries, choice.Id, source).ToArray();
                if (matches.Length == 0)
                {
                    entries.Add(new JsonObject
                    {
                        ["id"] = choice.Id, ["source"] = source, ["is_enabled"] = choice.Checked
                    });
                    continue;
                }

                foreach (var entry in matches)
                    entry["is_enabled"] = choice.Checked;
            }
        }

        string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            File.WriteAllText(temp, newRoot.ToJsonString(new JsonSerializerOptions { WriteIndented = true }));
            File.Replace(temp, path, path + ".mod-launcher.backup");
        }
        finally
        {
            File.Delete(temp);
        }
        return true;
    }

    private static IEnumerable<JsonObject> Matching(JsonArray entries, string id, string source) =>
        entries.OfType<JsonObject>().Where(entry =>
            (string?)entry["id"] == id && (string?)entry["source"] == source);
}
