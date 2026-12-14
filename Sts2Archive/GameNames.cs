using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.Win32;

namespace Sts2Archive;

internal sealed class GameNames
{
    private static readonly Dictionary<string, string> Tables = new(StringComparer.OrdinalIgnoreCase)
    {
        ["CHARACTER"] = "characters", ["CARD"] = "cards", ["RELIC"] = "relics", ["POTION"] = "potions",
        ["ENCOUNTER"] = "encounters", ["EVENT"] = "events", ["ACT"] = "acts", ["MODIFIER"] = "modifiers",
        ["ENCHANTMENT"] = "enchantments", ["MONSTER"] = "monsters", ["ANCIENT"] = "ancients",
        ["AFFLICTION"] = "afflictions"
    };
    private static readonly HashSet<string> Relevant = new(Tables.Values.Concat(
        ["rest_site_ui", "card_reward_ui", "merchant_room"]), StringComparer.OrdinalIgnoreCase);
    private static readonly EnumerationOptions Recurse = new()
    {
        RecurseSubdirectories = true, IgnoreInaccessible = true, AttributesToSkip = FileAttributes.ReparsePoint
    };
    private readonly Dictionary<(string Table, string Key), LocalText> _exact = [];
    private readonly Dictionary<(string Table, string Key), LocalText> _aliases = [];
    private sealed record LocalText(string Value, int Rank);
    public bool Loaded => _exact.Count > 0;
    public int ModPacks { get; private set; }

    public string Name(string raw)
    {
        if (raw.Length == 0 || raw == "NONE.NONE") return "—";
        var parts = raw.Split('.', 2);
        if (parts.Length != 2) return raw;
        string id = parts[1];
        if (raw.Equals("EVENT.NEOW", StringComparison.OrdinalIgnoreCase) &&
            Lookup("ancients", "NEOW.title") is string neow) return neow;
        if (!Tables.TryGetValue(parts[0], out var table)) return raw;
        return Lookup(table, id + ".title") ?? Lookup(table, id + ".name") ?? Lookup(table, id) ?? raw;
    }

    public string Title(JsonElement title)
    {
        string table = History.Text(title, "table");
        string key = History.Text(title, "key");
        return Lookup(table, key) ?? key;
    }

    public string Description(string raw)
    {
        var parts = raw.Split('.', 2);
        if (parts.Length != 2 || !Tables.TryGetValue(parts[0], out var table)) return "";
        return Lookup(table, parts[1] + ".description") ?? "";
    }

    public string RestAction(string id) => Lookup("rest_site_ui", $"OPTION_{id}.name") ?? id;

    private string? Lookup(string table, string key)
    {
        var lookup = (table.ToUpperInvariant(), key.ToUpperInvariant());
        if (!_exact.TryGetValue(lookup, out var found) && !_aliases.TryGetValue(lookup, out found))
            return null;
        return Regex.Replace(found.Value, @"\[(?:/?color(?:=[^\]]+)?|/?b|/?i|/?u|/?red|/?gold|/?green|/?blue)\]", "")
            .Replace("\\n", "\n");
    }

    public static GameNames LoadInstalled()
    {
        var names = new GameNames();
        var libraries = SteamLibraries();
        var installRoots = libraries.Select(library => Path.Combine(library, "steamapps", "common", "Slay the Spire 2"))
            .Where(Directory.Exists).ToArray();
        foreach (string install in installRoots)
            names.ReadPack(Path.Combine(install, "SlayTheSpire2.pck"), sourcePriority: 2);

        var modRoots = libraries.Select(library => Path.Combine(library, "steamapps", "workshop", "content", "2868840"))
            .Concat(installRoots.Select(install => Path.Combine(install, "mods")));
        var packs = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (string root in modRoots.Where(Directory.Exists))
        {
            try
            {
                foreach (string pack in Directory.EnumerateFiles(root, "*.pck", Recurse).Order(StringComparer.OrdinalIgnoreCase))
                    if (packs.Add(pack) && names.ReadPack(pack, sourcePriority: 1)) names.ModPacks++;
            }
            catch (Exception error) when (Storage.IsFileError(error)) { }
        }
        return names;
    }

    private static string[] SteamLibraries()
    {
        var roots = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var steam = Registry.GetValue(@"HKEY_CURRENT_USER\Software\Valve\Steam", "SteamPath", null) as string;
        if (string.IsNullOrWhiteSpace(steam))
            steam = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), "Steam");
        roots.Add(steam);
        try
        {
            var libraries = Path.Combine(steam, "steamapps", "libraryfolders.vdf");
            if (File.Exists(libraries))
                foreach (Match match in Regex.Matches(File.ReadAllText(libraries), "\"path\"\\s*\"([^\"]+)\""))
                    roots.Add(match.Groups[1].Value.Replace(@"\\", @"\"));
        }
        catch (Exception error) when (Storage.IsFileError(error)) { }
        return roots.ToArray();
    }

    // The resource directory gives offsets to small JSON tables, even for very large packs.
    // Assemblies and game assets are not loaded by this reader.
    internal bool ReadPack(string pack, int sourcePriority)
    {
        if (!File.Exists(pack)) return false;
        try
        {
            using var file = File.Open(pack, FileMode.Open, FileAccess.Read, FileShare.Read | FileShare.Delete);
            using var reader = new BinaryReader(file);
            if (reader.ReadUInt32() != 0x43504447) return false;
            uint version = reader.ReadUInt32();
            if (version is < 2 or > 4) return false;
            file.Position = 20;
            if ((reader.ReadUInt32() & 5) != 0) return false;
            long dataOffset = reader.ReadInt64();
            long directoryOffset = version == 2 ? 96 : reader.ReadInt64();
            if (dataOffset < 0 || directoryOffset < 0 || directoryOffset > file.Length - 4) return false;
            file.Position = directoryOffset;
            int count = reader.ReadInt32();
            if (count is < 0 or > 1000000) return false;
            var firstEntry = file.Position;
            List<PackTable> entries;
            try { entries = ReadDirectory(reader, count, dataOffset, hasEntryFlags: true); }
            catch (InvalidDataException) when (version == 2)
            {
                file.Position = firstEntry;
                entries = ReadDirectory(reader, count, dataOffset, hasEntryFlags: false);
            }
            bool loaded = false;
            foreach (var entry in entries)
            {
                try
                {
                    file.Position = entry.Offset;
                    ReadOnlyMemory<byte> data = reader.ReadBytes(entry.Length);
                    if (data.Span.StartsWith(new byte[] { 0xef, 0xbb, 0xbf })) data = data[3..];
                    using var json = JsonDocument.Parse(data, new JsonDocumentOptions
                        { AllowTrailingCommas = true, CommentHandling = JsonCommentHandling.Skip });
                    if (json.RootElement.ValueKind != JsonValueKind.Object) continue;
                    foreach (var item in json.RootElement.EnumerateObject())
                    {
                        if (item.Value.ValueKind != JsonValueKind.String ||
                            item.Value.GetString() is not { Length: > 0 and <= 24000 } value ||
                            string.IsNullOrWhiteSpace(value)) continue;
                        Add(_exact, entry.Table, item.Name, value, entry.Language * 10 + sourcePriority);
                        loaded = true;
                        if (entry.Scope.Length != 0)
                            AddAliases(entry, item.Name, value, entry.Language * 10 + sourcePriority);
                    }
                }
                catch (JsonException) { }
            }
            return loaded;
        }
        catch (Exception error) when (Storage.IsFileError(error) || error is InvalidDataException or ArgumentOutOfRangeException)
        {
            return false;
        }
    }

    private sealed record PackTable(string Table, string Scope, int Language, long Offset, int Length);

    private static List<PackTable> ReadDirectory(BinaryReader reader, int count, long dataOffset, bool hasEntryFlags)
    {
        var entries = new List<PackTable>();
        var file = reader.BaseStream;
        for (int i = 0; i < count; i++)
        {
            if (file.Length - file.Position < (hasEntryFlags ? 40 : 36)) throw new InvalidDataException();
            int pathLength = reader.ReadInt32();
            if (pathLength is < 1 or > 32768 || file.Length - file.Position < pathLength + (hasEntryFlags ? 36 : 32))
                throw new InvalidDataException();
            string path = Encoding.UTF8.GetString(reader.ReadBytes(pathLength)).TrimEnd('\0');
            if (path.Any(char.IsControl)) throw new InvalidDataException();
            long offset = reader.ReadInt64();
            long length = reader.ReadInt64();
            file.Position += 16;
            uint flags = hasEntryFlags ? reader.ReadUInt32() : 0;
            if ((flags & 3) != 0 || length is < 1 or > 8000000 || offset < 0 ||
                dataOffset > file.Length - length || offset > file.Length - length - dataOffset) continue;
            if (path.StartsWith("res://", StringComparison.Ordinal)) path = path[6..];
            var pieces = path.Split('/');
            if (pieces.Length < 3 || !pieces[^3].Equals("localization", StringComparison.OrdinalIgnoreCase) ||
                !pieces[^1].EndsWith(".json", StringComparison.OrdinalIgnoreCase)) continue;
            int language = pieces[^2].ToLowerInvariant() switch
            {
                "zhs" or "zh_cn" or "zh-hans" => 2, "eng" or "en" or "en-us" => 1, _ => 0
            };
            string table = pieces[^1][..^5];
            if (language != 0 && Relevant.Contains(table))
                entries.Add(new PackTable(table, pieces.Length >= 4 ? pieces[^4] : "", language, dataOffset + offset, (int)length));
        }
        return entries;
    }

    private static void Add(Dictionary<(string, string), LocalText> index, string table, string key, string value, int rank)
    {
        var lookup = (table.ToUpperInvariant(), key.ToUpperInvariant());
        if (!index.TryGetValue(lookup, out var current) || rank > current.Rank)
            index[lookup] = new LocalText(value, rank);
    }

    private void AddAliases(PackTable entry, string key, string value, int rank)
    {
        var dot = key.IndexOf('.');
        if (dot <= 0) return;
        string scope = entry.Scope.ToUpperInvariant();
        string id = key[..dot].ToUpperInvariant();
        string suffix = key[dot..];
        if (!id.StartsWith(scope + "-", StringComparison.Ordinal))
            Add(_aliases, entry.Table, scope + "-" + id + suffix, value, rank);

        // The two published Watcher builds used different starter and card ID conventions.
        if (scope == "WATCHER" && entry.Table.Equals("cards", StringComparison.OrdinalIgnoreCase) &&
            id.StartsWith("WATCHER_", StringComparison.Ordinal))
        {
            string legacy = id[8..];
            if (legacy.EndsWith("_P", StringComparison.Ordinal)) legacy = legacy[..^2];
            string modern = legacy is "STRIKE" or "DEFEND" ? legacy + "_WATCHER" : legacy;
            Add(_aliases, entry.Table, "WATCHER-" + modern + suffix, value, rank);
        }
    }
}