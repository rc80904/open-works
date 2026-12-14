using System.IO;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Unicode;

namespace Sts2ModLauncher;

internal sealed class PresetStore(string directory, string label = "预设")
{
    private static readonly JsonSerializerOptions Options = new()
    {
        WriteIndented = true,
        Encoder = JavaScriptEncoder.Create(UnicodeRanges.All)
    };

    public SortedDictionary<string, string[]> Read(string account)
    {
        string path = Path.Combine(directory, account + ".json");
        var presets = new SortedDictionary<string, string[]>(StringComparer.OrdinalIgnoreCase);
        if (!File.Exists(path))
            return presets;

        using var stream = File.OpenRead(path);
        var saved = JsonSerializer.Deserialize<Dictionary<string, string[]>>(stream)
            ?? throw new InvalidDataException($"{label}文件格式无效。");
        foreach (var (name, ids) in saved)
        {
            if (string.IsNullOrWhiteSpace(name) || ids is null || !presets.TryAdd(name, ids))
                throw new InvalidDataException($"{label}文件里有无效或重复的名称。");
        }
        return presets;
    }

    public void Write(string account, SortedDictionary<string, string[]> presets)
    {
        Directory.CreateDirectory(directory);
        string path = Path.Combine(directory, account + ".json");
        string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            File.WriteAllText(temp, JsonSerializer.Serialize(presets, Options));
            File.Move(temp, path, overwrite: true);
        }
        finally
        {
            File.Delete(temp);
        }
    }
}
