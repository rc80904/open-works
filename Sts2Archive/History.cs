using System.Text.Json;

namespace Sts2Archive;

internal sealed record RunEntry(LocatedRun Location, DateTimeOffset Start, long Duration, int Ascension,
    string Seed, string Mode, string Outcome, string Character, int Players, int Floors, string Cause)
{
    public bool Won => Outcome == "胜利";
    public bool Abandoned => Outcome == "放弃";
}

internal sealed record HistorySnapshot(RunEntry[] Runs, string[] Errors);
internal sealed record FloorEntry(int Floor, int Act, string Room, string Encounter, int? Hp, int? MaxHp, int? Gold,
    int? Damage, string Events, string[] Upgrades, string[] Rooms);
internal sealed record RunDetail(string[] Players, string[] PlayerIds, int OwnerIndex, PlayerDetail[] Details, string Build, string[] Acts, string[] Modifiers);
internal sealed record PlayerDetail(InventoryEntry[] Deck, InventoryEntry[] Relics, InventoryEntry[] Potions, FloorEntry[] Floors);
internal sealed record InventoryEntry(string Label, string Id, string Description)
{
    public override string ToString() => Label;
}

internal static class History
{
    private static readonly Dictionary<string, string> Modes = new()
    {
        ["standard"] = "标准", ["custom"] = "自定义", ["daily"] = "每日挑战", ["blitz"] = "闪击", ["dread"] = "恐惧"
    };
    private static readonly Dictionary<string, string> Rooms = new()
    {
        ["monster"] = "战斗", ["elite"] = "精英", ["boss"] = "首领", ["treasure"] = "宝箱",
        ["rest_site"] = "休息处", ["shop"] = "商店", ["unknown"] = "未知", ["event"] = "事件",
        ["ancient"] = "远古之民", ["unassigned"] = "未分配"
    };
    private static readonly Dictionary<string, string> Actions = new()
    {
        ["card_choices"] = "卡牌选项", ["cards_gained"] = "获得卡牌", ["cards_removed"] = "移除卡牌",
        ["upgraded_cards"] = "升级", ["downgraded_cards"] = "降级", ["cards_transformed"] = "转化",
        ["cards_enchanted"] = "附魔", ["relic_choices"] = "遗物选项", ["bought_relics"] = "购买遗物",
        ["relics_removed"] = "失去遗物", ["potion_choices"] = "药水选项", ["potion_used"] = "使用药水",
        ["potion_discarded"] = "丢弃药水", ["bought_potions"] = "购买药水", ["bought_colorless"] = "购买无色牌",
        ["ancient_choice"] = "远古之民选项", ["event_choices"] = "事件选择", ["rest_site_choices"] = "营火",
        ["completed_quests"] = "完成任务", ["blitz_merchant_choices"] = "闪击商人选项"
    };

    public static HistorySnapshot Scan(Storage storage, Profile[] profiles)
    {
        var runs = new List<RunEntry>();
        var errors = new List<string>();
        foreach (var location in storage.Runs(profiles))
        {
            try
            {
                using var document = Open(location);
                runs.Add(ReadEntry(location, document.RootElement));
            }
            catch (Exception error) when (Storage.IsFileError(error) || error is JsonException or
                ArgumentOutOfRangeException or FormatException or InvalidDataException)
            {
                errors.Add($"{location.Profile.Label} / {Path.GetFileName(location.Path)} · {error.Message}");
            }
        }
        return new HistorySnapshot(runs.OrderByDescending(run => run.Start).ToArray(), errors.ToArray());
    }

    public static IEnumerable<RunEntry> DistinctRuns(IEnumerable<RunEntry> rows) => rows
        .DistinctBy(run => (run.Location.Profile.Key.ToUpperInvariant(), run.Start, run.Seed,
            run.Mode, run.Character, run.Players, run.Outcome, run.Floors,
            FallbackFile: run.Seed.Length == 0 ? Path.GetFileName(run.Location.Path).ToUpperInvariant() : ""));

    private static JsonDocument Open(LocatedRun run)
    {
        using var file = File.Open(run.Path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
        Span<byte> header = stackalloc byte[3];
        if (file.Read(header) < header.Length || !header.SequenceEqual(new byte[] { 0xef, 0xbb, 0xbf })) file.Position = 0;
        return JsonDocument.Parse(file);
    }

    private static RunEntry ReadEntry(LocatedRun location, JsonElement root)
    {
        var players = Children(Get(root, "players"));
        if (players.Length == 0 || Number(root, "start_time") is not long started)
            throw new InvalidDataException("缺少玩家或开局时间。");
        var start = DateTimeOffset.FromUnixTimeSeconds(started);
        string? id = location.Profile.Account;
        var player = players.FirstOrDefault(p => id is not null && PlayerId(p) == id);
        string character = player.ValueKind != JsonValueKind.Undefined ? Id(player, "character") :
            players.Length == 1 ? Id(players[0], "character") : "";
        bool abandoned = Flag(root, "was_abandoned");
        string mode = Flag(root, "is_custom_game") ? "custom" : Text(root, "game_mode");
        string cause = Id(root, "killed_by_encounter");
        if (cause is "" or "NONE.NONE") cause = Id(root, "killed_by_event");
        return new RunEntry(location, start, Math.Max(0, Number(root, "run_time") ?? 0),
            SmallNumber(root, "ascension") ?? 0, Text(root, "seed"), mode.Length == 0 ? "standard" : mode,
            Flag(root, "win") ? "胜利" : abandoned ? "放弃" : "失败", character, players.Length,
            Chapters(root).Sum(chapter => chapter.Length), cause == "NONE.NONE" ? "" : cause);
    }

    public static RunDetail Detail(RunEntry run, GameNames names)
    {
        using var doc = Open(run.Location);
        var root = doc.RootElement;
        var players = Children(Get(root, "players"));
        var ids = players.Select(PlayerId).ToArray();
        var owner = run.Location.Profile.Account;
        int ownerIndex = owner is null ? (players.Length == 1 ? 0 : -1) : Array.IndexOf(ids, owner);
        var display = players.Select((player, i) =>
            $"{i + 1}. {names.Name(Id(player, "character"))}{(i == ownerIndex ? "（本账号）" : "")}").ToArray();
        var chapters = Chapters(root);
        var details = players.Select((player, i) =>
        {
            var floors = new List<FloorEntry>();
            for (int act = 0; act < chapters.Length; act++)
                foreach (var point in chapters[act])
                {
                    var stats = Children(Get(point, "player_stats"));
                    var stat = ids[i].Length == 0 ? default : stats.FirstOrDefault(s => Text(s, "player_id") == ids[i]);
                    if (stat.ValueKind == JsonValueKind.Undefined && (ids[i].Length == 0 || stats.All(s => Text(s, "player_id").Length == 0)))
                        stat = stats.ElementAtOrDefault(i);
                    var rooms = Children(Get(point, "rooms"));
                    string pointType = Text(point, "map_point_type");
                    string place = RoomName(pointType);
                    string[] roomTypes = rooms.Select(room => Text(room, "room_type")).Where(value => value.Length != 0).Distinct().ToArray();
                    if (pointType is "unknown" or "" or "unassigned" && roomTypes.Length != 0)
                        place = (pointType == "unknown" ? "问号 → " : "") + string.Join(" → ", roomTypes.Select(RoomName));
                    string encounter = string.Join(" / ", rooms.Select(r => names.Name(Id(r, "model_id"))).Where(s => s != "—"));
                    string[] visited = rooms.Select(room => RoomDetails(room, names)).ToArray();
                    var events = Actions.Select(pair =>
                        (pair.Value, Items: pair.Key == "rest_site_choices" ?
                            Children(Get(stat, pair.Key)).Select(ReadId).Where(v => v.Length > 0).Select(names.RestAction).ToArray() :
                            Values(Get(stat, pair.Key), names)))
                        .Where(item => item.Items.Length > 0)
                        .Select(item => item.Value + "：" + string.Join("、", item.Items));
                    floors.Add(new FloorEntry(floors.Count, act + 1, place, encounter,
                        SmallNumber(stat, "current_hp"), SmallNumber(stat, "max_hp"), SmallNumber(stat, "current_gold"),
                        SmallNumber(stat, "damage_taken"), string.Join("；", events),
                        Values(Get(stat, "upgraded_cards"), names), visited));
                }
            return new PlayerDetail(Inventory(Get(player, "deck"), names), Inventory(Get(player, "relics"), names),
                Inventory(Get(player, "potions"), names), floors.ToArray());
        }).ToArray();
        return new RunDetail(display, ids, ownerIndex, details, Text(root, "build_id"),
            Values(Get(root, "acts"), names), Values(Get(root, "modifiers"), names));
    }

    public static string ModeName(string key) => Modes.GetValueOrDefault(key, key);
    private static string RoomName(string key) => Rooms.GetValueOrDefault(key, key.Length == 0 ? "—" : key);
    public static string Duration(long seconds)
    {
        if (seconds is <= 0 or >= 315360000) return "—";
        var time = TimeSpan.FromSeconds(seconds);
        var minutes = time.ToString(@"mm\:ss");
        return time.TotalHours < 1 ? minutes : $"{(long)time.TotalHours}:{minutes}";
    }

    private static JsonElement[][] Chapters(JsonElement root)
    {
        var points = Children(Get(root, "map_point_history"));
        if (points.Length != 0 && points[0].ValueKind == JsonValueKind.Object) return [points];
        return points.Select(Children).ToArray();
    }

    private static string RoomDetails(JsonElement room, GameNames names)
    {
        string name = names.Name(Id(room, "model_id"));
        var monsters = Values(Get(room, "monster_ids"), names);
        int turns = SmallNumber(room, "turns_taken") ?? 0;
        return string.Join(" · ", new[]
        {
            RoomName(Text(room, "room_type")), name == "—" ? "" : name,
            monsters.Length == 0 ? "" : "敌人 " + string.Join("、", monsters),
            turns == 0 ? "" : $"{turns} 回合"
        }.Where(part => part.Length > 0));
    }

    private static InventoryEntry[] Inventory(JsonElement value, GameNames names) => Children(value)
        .Select(item => (Label: Describe(item, names), Id: ReadId(item)))
        .Where(item => item.Label.Length > 0 && item.Label != "—")
        .Select(item => new InventoryEntry(item.Label, item.Id, names.Description(item.Id))).ToArray();

    private static string[] Values(JsonElement value, GameNames names) => Children(value)
        .Select(item => Describe(item, names)).Where(s => !string.IsNullOrWhiteSpace(s)).ToArray();

    private static string Describe(JsonElement item, GameNames names)
    {
        if (item.ValueKind == JsonValueKind.String) return names.Name(item.GetString() ?? "");
        if (item.ValueKind != JsonValueKind.Object) return "";
        string id = ReadId(item);
        if (id.Length == 0) id = Id(item, "choice");
        if (id.Length == 0) id = Id(item, "model_id");
        string title = names.Title(Get(item, "title"));
        string label = title.Length > 0 ? title : id.Length > 0 ? names.Name(id) : Text(item, "TextKey");
        var original = Get(item, "original_card");
        var transformed = Get(item, "final_card");
        if (original.ValueKind != JsonValueKind.Undefined && transformed.ValueKind != JsonValueKind.Undefined)
            label = $"{Describe(original, names)} → {Describe(transformed, names)}";
        if (label.Length == 0)
            foreach (string key in new[] { "card", "choice", "relic", "potion" })
            {
                label = Describe(Get(item, key), names);
                if (label.Length > 0) break;
            }
        if (label.Length == 0) label = Text(item, "type");
        if (label.Length == 0) return "";
        if (SmallNumber(item, "current_upgrade_level") is int upgrades && upgrades > 0)
            label += upgrades == 1 ? " +" : $" +{upgrades}";
        if (Get(item, "enchantment") is { ValueKind: JsonValueKind.Object } enchantment && Text(enchantment, "id") is { Length: > 0 } enchant)
            label += $" · {names.Name(enchant)}";
        if (SmallNumber(item, "floor_added_to_deck") is int floor)
            label += $"（第 {floor} 层获得）";
        if (Get(item, "was_picked").ValueKind == JsonValueKind.True || Get(item, "was_chosen").ValueKind == JsonValueKind.True)
            label += " ✓";
        return label;
    }

    internal static JsonElement Get(JsonElement item, string key) =>
        item.ValueKind == JsonValueKind.Object && item.TryGetProperty(key, out var value) ? value : default;
    internal static JsonElement[] Children(JsonElement value) =>
        value.ValueKind == JsonValueKind.Array ? value.EnumerateArray().ToArray() : [];
    internal static string Text(JsonElement item, string key) => Get(item, key) switch
    {
        { ValueKind: JsonValueKind.String } value => value.GetString() ?? "",
        { ValueKind: JsonValueKind.Number } value => value.GetRawText(),
        _ => ""
    };
    private static string Id(JsonElement item, string key) => ReadId(Get(item, key));
    private static string ReadId(JsonElement item) => item.ValueKind == JsonValueKind.String
        ? item.GetString() ?? "" : Text(item, "id");

    private static bool Flag(JsonElement item, string key) => Get(item, key).ValueKind == JsonValueKind.True;
    private static string PlayerId(JsonElement item) => Text(item, "id");
    private static long? Number(JsonElement item, string key) => long.TryParse(Text(item, key), out long value) ? value : null;
    private static int? SmallNumber(JsonElement item, string key) => int.TryParse(Text(item, key), out int value) ? value : null;
}
