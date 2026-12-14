#if DEBUG
using System.Drawing.Imaging;
using System.Text.Json;

namespace Sts2Archive;

internal static class Verification
{
    public static void Run(string work)
    {
        Directory.CreateDirectory(work);
        string report = Path.Combine(work, "verification.txt");
        try
        {
            var check = new List<string>();
            var game = new Storage(Storage.GameRoot, null);
            GameNames names = GameNames.LoadInstalled();
            Require(names.Loaded && names.Name("CARD.BASH") != "CARD.BASH" &&
                names.Name("CHARACTER.IRONCLAD") != "CHARACTER.IRONCLAD", "原版中文名称可以读取");
            Require(names.ModPacks >= 5, "创意工坊资源目录读取");
            var modIds = new[] { "CHARACTER.WATCHER", "CHARACTER.WATCHER-WATCHER", "CARD.WATCHER-ERUPTION",
                "RELIC.WATCHER-PURE_WATER", "CARD.GENSOKYOSPIRE-SEARING_VENGEFUL_SPIRIT",
                "RELIC.GENSOKYOSPIRE-OLD_PSYCHE_LOCK", "POTION.GENSOKYOSPIRE-SPRING_OF_DAIYOUSEI",
                "ACT.ACTSFROMTHEPAST-EXORDIUM_ACT", "CARD.THINGS_SURRENDER",
                "RELIC.TOUHOUANCIENTS-ZHANGEWEILAIBA" };
            Require(modIds.All(id => names.Name(id) != id), "未解析模组 ID：" + string.Join(", ", modIds.Where(id => names.Name(id) == id)));
            Require(names.Name("CARD.UNINSTALLED-MISSING") == "CARD.UNINSTALLED-MISSING", "未知内容保留 ID");
            check.Add($"索引 {names.ModPacks} 个含相关本地化的模组包。");
            check.Add("模组名称：" + string.Join(" / ", modIds.Select(names.Name)));
            var profiles = game.Profiles();
            var real = History.Scan(game, profiles);
            Require(real.Errors.Length == 0 && real.Runs.Length > 1000, "实机历史成功读取");
            var sample = real.Runs.First(r => r.Players > 1 && r.Floors > 10);
            var detail = History.Detail(sample, names);
            Require(detail.Players.Length == sample.Players && detail.Details.All(p => p.Deck.Length > 0 &&
                p.Floors.Any(f => f.Hp is not null)), "联机记录能分别读取牌组和逐层生命");
            var watcherRecords = real.Runs.Where(run => run.Character.StartsWith("CHARACTER.WATCHER", StringComparison.Ordinal)).ToArray();
            Require(watcherRecords.Length > 20 && watcherRecords.All(run => names.Name(run.Character) != run.Character),
                "真实观者历史的新旧角色 ID 都能读取中文");
            var watcher = watcherRecords.First(run => run.Character == "CHARACTER.WATCHER-WATCHER");
            var watcherDetail = History.Detail(watcher, names);
            Require(watcherDetail.Details.SelectMany(player => player.Deck).Any(card =>
                card.Id.StartsWith("CARD.WATCHER-", StringComparison.Ordinal) && !card.Label.StartsWith(card.Id, StringComparison.Ordinal)),
                "真实观者牌组的模组卡牌显示名称");
            PlayerDetail[] playerDetails = detail.Details;
            Require(detail.PlayerIds.Distinct().Count() == sample.Players && detail.OwnerIndex >= 0, "玩家 ID 一一对应");
            Require(playerDetails.SelectMany(player => player.Floors).Any(floor => floor.Upgrades.Length > 0) &&
                playerDetails.SelectMany(player => player.Floors).Any(floor => floor.Events.Contains("卡牌选项：")) &&
                playerDetails.SelectMany(player => player.Floors).Any(floor => floor.Room.StartsWith("问号 →") && floor.Rooms.Length > 0),
                "真实历史含选牌、升级和问号实际房间");
            check.Add($"真实观者战绩 {watcherRecords.Length} 局，联机玩家、嵌套选牌、升级层数与实际房间已核对。");
            var byVersion = real.Runs.Select(run =>
            {
                using var doc = JsonDocument.Parse(File.ReadAllBytes(run.Location.Path));
                return History.Text(doc.RootElement, "schema_version");
            }).Distinct().Order();
            check.Add($"真实数据 {real.Runs.Length} 份，档位 {profiles.Length}，格式 {string.Join(",", byVersion)}，解析失败 {real.Errors.Length}。");
            check.Add($"原版名称 {names.Name("CHARACTER.IRONCLAD")} / {names.Name("CARD.BASH")}。");

            string sandbox = Path.Combine(work, $"fixture-{Guid.NewGuid():N}");
            string archiveFolder = Path.Combine(AppContext.BaseDirectory, $"fixture-{Guid.NewGuid():N}");
            Require(!Path.GetPathRoot(sandbox)!.Equals(Path.GetPathRoot(archiveFolder), StringComparison.OrdinalIgnoreCase),
                "归档试验跨磁盘");
            var fixtureProfile = new Profile(@"default\profile1", "本地档位", null);
            string source = Path.Combine(sandbox, fixtureProfile.Key, "saves", "history");
            Directory.CreateDirectory(source);
            var first = Path.Combine(source, "1700000001.run");
            var second = Path.Combine(source, "1700000002.run");
            var third = Path.Combine(source, "1700000003.run");
            var ongoing = Path.Combine(source, "..", "current_run.save");
            string nested = Path.Combine(source, "history");
            Directory.CreateDirectory(nested);
            var ignored = Path.Combine(nested, "1700000004.run");
            byte[] sampleBytes = File.ReadAllBytes(sample.Location.Path);
            foreach (string file in new[] { first, second, third, ongoing, ignored })
                File.WriteAllBytes(file, sampleBytes);
            var storage = new Storage(sandbox, archiveFolder, () => false);
            var scope = storage.Profiles();
            Require(scope.Length == 1 && scope[0].Key == fixtureProfile.Key, "发现测试档位");
            var plan = storage.Plan(scope, false, 1);
            Require(plan.Length == 2 && plan.All(item => item.Source != third), "按档保留最新一局且只处理直接 .run");
            Directory.CreateDirectory(Path.GetDirectoryName(plan[0].Destination)!);
            File.WriteAllText(plan[0].Destination, "different content");
            var result = storage.Execute(plan);
            Require(result.Moved == 1 && result.Errors.Count == 1 && File.Exists(plan[0].Source) && !File.Exists(plan[1].Source),
                "同名冲突保留原文件，其他项目成功");
            Require(File.ReadAllBytes(plan[1].Destination).SequenceEqual(sampleBytes) && File.Exists(ongoing) && File.Exists(ignored),
                "跨盘字节完整且进行中战局、嵌套目录仍在");

            File.WriteAllBytes(plan[0].Destination, sampleBytes);
            var retry = storage.Execute(storage.Plan(scope, false, 1));
            Require(retry.Identical == 1 && retry.Errors.Count == 0 && !File.Exists(plan[0].Source),
                "相同文件可安全重试");
            Require(History.Scan(storage, scope).Runs.Length == 3, "同时查看留存和归档数据");
            var restore = storage.Plan(scope, true, 0);
            var blocked = new Storage(sandbox, archiveFolder, () => true).Execute(restore);
            Require(blocked.Moved == 0 && blocked.Errors.Count == 1 && restore.All(item => File.Exists(item.Source)),
                "游戏运行时阻止转移");
            var returned = storage.Execute(restore);
            Require(returned.Moved == 2 && returned.Errors.Count == 0 &&
                new[] { first, second, third }.All(path => File.ReadAllBytes(path).SequenceEqual(sampleBytes)),
                "从归档还原并逐字节核对");
            check.Add("跨盘归档、还原、保留最近、保护进行中战局和嵌套目录、游戏运行阻拦、同名冲突与可重试全部通过。");

            using var main = new MainForm(Storage.GameRoot, null, _ => { }, loadOnShow: false);
            ShowOffScreen(main);
            main.ApplySnapshot(profiles, real, names, sample.Location.Profile.Key);
            var boxes = main.Controls[0].Controls.OfType<FlowLayoutPanel>().SelectMany(row => row.Controls.OfType<ComboBox>()).ToArray();
            Require(boxes.Length == 7 && boxes.All(box => box.SelectedIndex >= 0 &&
                !string.IsNullOrWhiteSpace(box.GetItemText(box.SelectedItem))), "档位与筛选下拉框含有效显示文字");
            check.Add("筛选选择：" + string.Join(" / ", boxes.Select(box => box.GetItemText(box.SelectedItem))));
            main.Refresh();
            Application.DoEvents();
            using var overview = new Bitmap(main.Width, main.Height);
            main.DrawToBitmap(overview, new Rectangle(Point.Empty, overview.Size));
            overview.Save(Path.Combine(work, "overview.png"), ImageFormat.Png);
            var tabs = main.Controls[0].Controls.OfType<TabControl>().Single();
            tabs.SelectedIndex = 1;
            main.Refresh();
            Application.DoEvents();
            var historyGrid = tabs.TabPages[1].Controls[0].Controls.OfType<DataGridView>().Single();
            Require(historyGrid.Rows.Count > 800, "正常战绩列表填充");
            main.DrawToBitmap(overview, new Rectangle(Point.Empty, overview.Size));
            overview.Save(Path.Combine(work, "history.png"), ImageFormat.Png);
            using var form = new DetailForm(sample, detail);
            ShowOffScreen(form);
            using var image = new Bitmap(form.Width, form.Height);
            form.DrawToBitmap(image, new Rectangle(Point.Empty, image.Size));
            image.Save(Path.Combine(work, "detail.png"), ImageFormat.Png);
            var runTabs = form.Controls[0].Controls.OfType<TabControl>().Single();
            var selector = form.Controls[0].Controls.OfType<FlowLayoutPanel>().Single().Controls.OfType<ComboBox>().Single();
            selector.SelectedIndex = Enumerable.Range(0, detail.Players.Length).First(i => i != detail.OwnerIndex);
            runTabs.SelectedIndex = 1;
            form.PerformLayout();
            Application.DoEvents();
            form.DrawToBitmap(image, new Rectangle(Point.Empty, image.Size));
            image.Save(Path.Combine(work, "route.png"), ImageFormat.Png);
            var route = runTabs.TabPages[1].Controls.OfType<FlowLayoutPanel>().Single();
            var roomButtons = route.Controls.OfType<FlowLayoutPanel>().SelectMany(g => g.Controls.OfType<Button>()).ToArray();
            Require(roomButtons.Length == detail.Details[selector.SelectedIndex].Floors.Length, "路线节点数量对应实际记录");
            roomButtons[2].PerformClick();
            var floorsGrid = runTabs.TabPages[0].Controls[0].Controls.OfType<DataGridView>().Single();
            Require(runTabs.SelectedIndex == 0 && floorsGrid.CurrentRow?.Cells[0].Value is 2, "点击路线节点进入对应楼层");
            runTabs.SelectedIndex = 2;
            var upgrades = runTabs.TabPages[2].Controls.OfType<DataGridView>().Single();
            Require(upgrades.Rows.Count == detail.Details[selector.SelectedIndex].Floors.Sum(f => f.Upgrades.Length), "队友升级表对齐");
            runTabs.SelectedIndex = 3;
            var deck = runTabs.TabPages[3].Controls[0].Controls[0].Controls.OfType<ListBox>().Single();
            Require(deck.Items.Count == detail.Details[selector.SelectedIndex].Deck.Length, "显示队友牌组");
            deck.SelectedIndex = 0;
            var info = runTabs.TabPages[3].Controls[0].Controls.OfType<TextBox>().Single();
            Require(info.Text.Contains(detail.Details[selector.SelectedIndex].Deck[0].Id), "点击卡牌读取 ID 与详情");
            check.Add("验证单局界面：切换队友、路线跳转、升级记录和物品点击。");
            File.WriteAllLines(report, check);
            Environment.ExitCode = 0;
        }
        catch (Exception error)
        {
            File.WriteAllText(report, error.ToString());
            Environment.ExitCode = 1;
        }
    }

    private static void ShowOffScreen(Form form)
    {
        form.StartPosition = FormStartPosition.Manual;
        form.Location = new Point(SystemInformation.VirtualScreen.Right + 120, 50);
        form.Show();
        form.PerformLayout();
        Application.DoEvents();
    }

    private static void Require(bool ok, string check)
    {
        if (!ok) throw new InvalidOperationException(check);
    }
}
#endif
