using System.Globalization;

namespace Sts2Archive;

internal sealed class MainForm : Form
{
    private static readonly Color Paper = Color.FromArgb(243, 246, 248);
    private static readonly Color Ink = Color.FromArgb(29, 46, 63);
    private static readonly Color Muted = Color.FromArgb(79, 100, 117);
    private static readonly Color Accent = Color.FromArgb(14, 106, 102);

    private readonly string _saveRoot;
    private readonly Action<string> _savePreference;
    private string? _archive;
    private Profile[] _profiles = [];
    private HistorySnapshot _snapshot = new([], []);
    private GameNames _names = new();
    private RunEntry[] _visible = [];
    private bool _updating;
    private bool _busy;
    private readonly bool _loadOnShow;

    private readonly ComboBox _profile = Combo(215);
    private readonly ComboBox _source = Combo(117);
    private readonly ComboBox _mode = Combo(110);
    private readonly ComboBox _character = Combo(126);
    private readonly ComboBox _players = Combo(112);
    private readonly ComboBox _ascension = Combo(102);
    private readonly ComboBox _outcome = Combo(109);
    private readonly TextBox _search = new() { Width = 154, PlaceholderText = "搜索角色、种子、败因" };
    private readonly NumericUpDown _keep = new() { Width = 65, Maximum = 100000 };
    private readonly Button _pick = Button("选择目录");
    private readonly Button _move = Button("归档战绩", true);
    private readonly Button _restore = Button("还原战绩");
    private readonly Button _refresh = Button("刷新");
    private readonly Button _issues = Button("查看问题");
    private readonly Button _details = Button("查看选中战绩", true);

    private readonly Label _archiveDisplay = Label("", 10, Muted);
    private readonly Label _status = Label("", 10, Muted);
    private readonly Label _scope = Label("", 10, Muted);
    private readonly FlowLayoutPanel _cards = new() { Dock = DockStyle.Fill, WrapContents = false, AutoScroll = true };
    private readonly DataGridView _runs = Grid();
    private readonly DataGridView _summary = Grid();
    private readonly ComboBox _group = Combo(145);
    private readonly TabControl _tabs = new() { Dock = DockStyle.Fill };
    private readonly List<string> _transferErrors = [];

    public MainForm(string saveRoot, string? archive, Action<string> savePreference, bool loadOnShow = true)
    {
        _saveRoot = saveRoot;
        _archive = archive;
        _savePreference = savePreference;
        _loadOnShow = loadOnShow;
        Text = "STS2 战绩归档";
        Font = new Font("Microsoft YaHei UI", 10);
        ForeColor = Ink;
        BackColor = Paper;
        MinimumSize = new Size(1020, 650);
        ClientSize = new Size(1260, 790);
        AutoScaleMode = AutoScaleMode.Dpi;
        StartPosition = FormStartPosition.CenterScreen;

        var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 7, Padding = new Padding(18, 12, 18, 8) };
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 51));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 50));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 34));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 48));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 32));
        layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 37));
        Controls.Add(layout);

        var title = Label("STS2 战绩归档", 21, Ink, true);
        title.Dock = DockStyle.Fill;
        layout.Controls.Add(title, 0, 0);

        var operations = Row();
        operations.Controls.AddRange([Caption("档位"), _profile, _pick, Caption("每档保留最近"), _keep, Caption("局"), _move, _restore, _refresh]);
        layout.Controls.Add(operations, 0, 1);
        _archiveDisplay.Dock = DockStyle.Fill;
        _archiveDisplay.AutoEllipsis = true;
        layout.Controls.Add(_archiveDisplay, 0, 2);

        var filters = Row();
        filters.WrapContents = true;
        filters.Controls.AddRange([_source, _mode, _character, _players, _ascension, _outcome, _search]);
        layout.Controls.Add(filters, 0, 3);
        _scope.Dock = DockStyle.Fill;
        layout.Controls.Add(_scope, 0, 4);

        BuildTabs();
        layout.Controls.Add(_tabs, 0, 5);
        var bottom = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 1 };
        bottom.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        bottom.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 110));
        _status.Dock = DockStyle.Fill;
        _issues.Dock = DockStyle.Fill;
        _issues.Margin = new Padding(0);
        _status.AutoEllipsis = true;
        bottom.Controls.Add(_status, 0, 0);
        bottom.Controls.Add(_issues, 1, 0);
        layout.Controls.Add(bottom, 0, 6);

        SetOptions(_source, [new("", "全部位置"), new("archive", "仅归档"), new("live", "仅游戏中")]);
        SetOptions(_players, [new("", "全部人数"), new("1", "单人"), new("2", "多人")]);
        SetOptions(_outcome, [new("", "全部结果"), new("胜利", "胜利"), new("失败", "失败"), new("放弃", "放弃")]);
        SetOptions(_group, [new("character", "按角色"), new("mode", "按游戏模式"), new("ascension", "按进阶"),
            new("players", "按人数"), new("cause", "按失败原因"), new("month", "按月份")]);

        _profile.SelectedIndexChanged += (_, _) => { if (!_updating) PopulateFilters(true); };
        foreach (var filter in new[] { _source, _mode, _character, _players, _ascension, _outcome, _group })
            filter.SelectedIndexChanged += (_, _) => { if (!_updating) Render(); };
        _search.TextChanged += (_, _) => Render();
        _pick.Click += async (_, _) => await ChooseDirectory();
        _refresh.Click += async (_, _) => await Reload(loadNames: true);
        _move.Click += async (_, _) => await Transfer(false);
        _restore.Click += async (_, _) => await Transfer(true);
        _issues.Click += (_, _) => ShowIssues();
        _details.Click += (_, _) => OpenRun();
        _runs.CellDoubleClick += (_, e) => { if (e.RowIndex >= 0) OpenRun(); };
        _runs.KeyDown += (_, e) => { if (e.KeyCode == Keys.Enter) { e.SuppressKeyPress = true; OpenRun(); } };
        FormClosing += (_, e) => { if (_busy) { e.Cancel = true; _status.Text = "请等当前操作完成。"; } };
        Shown += async (_, _) => { if (_loadOnShow) await Reload(loadNames: true); };
        UpdateArchiveCaption();
    }

    private void BuildTabs()
    {
        var summary = new TabPage("数据概览") { BackColor = Paper, Padding = new Padding(9) };
        var summaryLayout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 3 };
        summaryLayout.RowStyles.Add(new RowStyle(SizeType.Absolute, 92));
        summaryLayout.RowStyles.Add(new RowStyle(SizeType.Absolute, 44));
        summaryLayout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        summaryLayout.Controls.Add(_cards, 0, 0);
        var groupRow = Row();
        groupRow.Controls.AddRange([Caption("汇总方式"), _group, Caption("胜率 = 胜局 ÷ 全部战绩（含放弃）")]);
        summaryLayout.Controls.Add(groupRow, 0, 1);
        Columns(_summary, ("分组", 155), ("局数", 85), ("胜利", 85), ("失败", 85), ("放弃", 85),
            ("胜率", 110), ("平均时长", 110), ("平均经过层数", 115));
        summaryLayout.Controls.Add(_summary, 0, 2);
        summary.Controls.Add(summaryLayout);

        var history = new TabPage("战绩列表") { BackColor = Paper, Padding = new Padding(9) };
        var historyLayout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 2 };
        historyLayout.RowStyles.Add(new RowStyle(SizeType.Absolute, 45));
        historyLayout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        var detailRow = Row();
        detailRow.Controls.AddRange([_details, Caption("双击战绩可查看最终牌组、遗物与逐层记录")]);
        historyLayout.Controls.Add(detailRow, 0, 0);
        Columns(_runs, ("开局时间", 155), ("角色", 145), ("结果", 66), ("进阶", 65), ("模式", 100), ("人数", 65),
            ("时长", 75), ("经过层数", 85), ("位置", 85), ("败因", 180));
        historyLayout.Controls.Add(_runs, 0, 1);
        history.Controls.Add(historyLayout);
        _tabs.TabPages.AddRange([summary, history]);
    }

    private async Task ChooseDirectory()
    {
        using var dialog = new FolderBrowserDialog
        {
            Description = "请选择用于保存 STS2 战绩的目录。工具会在其中建立 STS2-RunHistory 子目录。",
            UseDescriptionForTitle = true, SelectedPath = _archive ?? "", ShowNewFolderButton = true
        };
        if (dialog.ShowDialog(this) != DialogResult.OK) return;
        try
        {
            new Storage(_saveRoot, dialog.SelectedPath).Plan([], false, 0);
            _savePreference(dialog.SelectedPath);
            _archive = dialog.SelectedPath;
            UpdateArchiveCaption();
            await Reload();
        }
        catch (Exception error) when (Storage.IsFileError(error))
        {
            MessageBox.Show(this, error.Message, "无法使用该目录", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }

    private async Task Reload(bool loadNames = false)
    {
        SetBusy(true, "正在读取战绩……");
        var selected = Selected(_profile);
        try
        {
            var result = await Task.Run(() =>
            {
                var storage = new Storage(_saveRoot, _archive);
                var profiles = storage.Profiles();
                var names = loadNames ? GameNames.LoadInstalled() : _names;
                return (profiles, History.Scan(storage, profiles), names);
            });
            ApplySnapshot(result.profiles, result.Item2, result.names, selected);
            _status.Text = $"已读取 {_snapshot.Runs.Length:N0} 份文件"
                + (_snapshot.Errors.Length == 0 ? "" : $" · {_snapshot.Errors.Length:N0} 份无法读取")
                + (_names.Loaded ? $" · 已索引 {_names.ModPacks:N0} 个模组资源包" : " · 未找到可用本地化资源，显示游戏 ID");
        }
        catch (Exception error) when (Storage.IsFileError(error) || error is ArgumentException)
        {
            _status.Text = error.Message;
        }
        finally { SetBusy(false); }
    }

    internal void ApplySnapshot(Profile[] profiles, HistorySnapshot snapshot, GameNames names, string? selected)
    {
        _profiles = profiles;
        _snapshot = snapshot;
        _names = names;
        _updating = true;
        SetOptions(_profile, profiles.Select(p => new Choice(p.Key, p.Label)).Prepend(new Choice("", "全部档位")),
            selected ?? profiles.FirstOrDefault()?.Key);
        _updating = false;
        PopulateFilters(false);
    }

    private void UpdateArchiveCaption() => _archiveDisplay.Text = _archive is null
        ? "归档目录尚未选择。可先查看游戏里的战绩。"
        : $"归档位置   {Path.Combine(_archive, "STS2-RunHistory")}";

    private Profile[] Selection() => _profiles.Where(profile => Selected(_profile) is "" ||
        profile.Key.Equals(Selected(_profile), StringComparison.OrdinalIgnoreCase)).ToArray();

    private void PopulateFilters(bool reset)
    {
        var allowed = Selection().Select(p => p.Key).ToHashSet(StringComparer.OrdinalIgnoreCase);
        var available = _snapshot.Runs.Where(run => allowed.Contains(run.Location.Profile.Key)).ToArray();
        _updating = true;
        SetOptions(_mode, available.Select(r => r.Mode).Distinct().Order().Select(mode => new Choice(mode, History.ModeName(mode)))
            .Prepend(new Choice("", "全部模式")), reset ? "" : Selected(_mode));
        SetOptions(_character, available.Select(r => r.Character.Length == 0 ? "?" : r.Character).Distinct()
            .Select(id => new Choice(id, Character(id))).OrderBy(c => c.Label).Prepend(new Choice("", "全部角色")),
            reset ? "" : Selected(_character));
        SetOptions(_ascension, available.Select(r => r.Ascension).Distinct().Order()
            .Select(level => new Choice(level.ToString(CultureInfo.InvariantCulture), $"进阶 {level}"))
            .Prepend(new Choice("", "全部进阶")), reset ? "" : Selected(_ascension));
        _updating = false;
        Render();
    }

    private string Character(string key) => key is "" or "?" ? "未识别本账号角色" : _names.Name(key);

    private void Render()
    {
        if (_updating) return;
        var allowed = Selection().Select(p => p.Key).ToHashSet(StringComparer.OrdinalIgnoreCase);
        var inScope = _snapshot.Runs.Where(run => allowed.Contains(run.Location.Profile.Key)).ToArray();
        _scope.Text = $"所选档位中   游戏目录 {inScope.Count(r => !r.Location.Archived):N0} 份   ·   归档目录 {inScope.Count(r => r.Location.Archived):N0} 份";
        var source = Selected(_source);
        var mode = Selected(_mode);
        var character = Selected(_character);
        var players = Selected(_players);
        var ascension = Selected(_ascension);
        var outcome = Selected(_outcome);
        var query = _search.Text.Trim();
        var scoped = inScope.Where(run =>
            (source.Length == 0 || run.Location.Archived == (source == "archive")) &&
            (mode.Length == 0 || mode == run.Mode) &&
            (character.Length == 0 || character == (run.Character.Length == 0 ? "?" : run.Character)) &&
            (players.Length == 0 || (players == "1" ? run.Players == 1 : run.Players > 1)) &&
            (ascension.Length == 0 || ascension == run.Ascension.ToString(CultureInfo.InvariantCulture)) &&
            (outcome.Length == 0 || outcome == run.Outcome) &&
            (query.Length == 0 || new[] { run.Seed, run.Character, Character(run.Character), run.Cause, _names.Name(run.Cause) }
                .Any(value => value.Contains(query, StringComparison.OrdinalIgnoreCase))));
        _visible = History.DistinctRuns(scoped).ToArray();
        RenderCards();
        RenderStats();
        _runs.Rows.Clear();
        foreach (var run in _visible)
        {
            var index = _runs.Rows.Add(run.Start.ToLocalTime().ToString("yyyy-MM-dd HH:mm"), Character(run.Character),
                run.Outcome, run.Ascension, History.ModeName(run.Mode), run.Players, History.Duration(run.Duration), run.Floors,
                run.Location.Archived ? "归档" : "游戏目录", _names.Name(run.Cause));
            _runs.Rows[index].Tag = run;
        }
        _details.Enabled = _visible.Length > 0;
        UpdateButtons();
    }

    private void RenderCards()
    {
        _cards.SuspendLayout();
        var old = _cards.Controls.Cast<Control>().ToArray();
        _cards.Controls.Clear();
        foreach (var control in old) control.Dispose();
        var wins = _visible.Count(run => run.Won);
        var abandoned = _visible.Count(run => run.Abandoned);
        AddCard("战绩", _visible.Length.ToString("N0"));
        AddCard("胜利", wins.ToString("N0"));
        AddCard("失败", (_visible.Length - wins - abandoned).ToString("N0"));
        AddCard("放弃", abandoned.ToString("N0"));
        AddCard("胜率", Rate(wins, _visible.Length));
        AddCard("平均时长", AverageDuration(_visible));
        _cards.ResumeLayout();
    }

    private void AddCard(string title, string value)
    {
        var card = new Panel { Width = 146, Height = 73, BackColor = Color.White, Margin = new Padding(0, 4, 10, 0) };
        var label = Label(title, 9, Muted);
        label.SetBounds(13, 7, 123, 22);
        var number = Label(value, 17, Accent, true);
        number.SetBounds(13, 29, 124, 36);
        card.Controls.AddRange([label, number]);
        _cards.Controls.Add(card);
    }

    private void RenderStats()
    {
        var group = Selected(_group);
        string Name(RunEntry run) => group switch
        {
            "mode" => History.ModeName(run.Mode),
            "ascension" => $"进阶 {run.Ascension:00}",
            "players" => run.Players == 1 ? "单人" : $"{run.Players} 人",
            "cause" => _names.Name(run.Cause),
            "month" => run.Start.ToLocalTime().ToString("yyyy-MM"),
            _ => Character(run.Character)
        };
        var groups = _visible.Where(r => group != "cause" || (!r.Won && !r.Abandoned)).GroupBy(Name);
        var ordered = group == "month" ? groups.OrderByDescending(g => g.Key) : groups.OrderByDescending(g => g.Count()).ThenBy(g => g.Key);
        _summary.Rows.Clear();
        foreach (var rows in ordered)
        {
            var data = rows.ToArray();
            var wins = data.Count(r => r.Won);
            var abandoned = data.Count(r => r.Abandoned);
            _summary.Rows.Add(rows.Key, data.Length, wins, data.Length - wins - abandoned, abandoned,
                Rate(wins, data.Length), AverageDuration(data), data.Average(run => run.Floors).ToString("0.0"));
        }
    }

    private async Task Transfer(bool restore)
    {
        var selected = Selection();
        if (selected.Length == 0 || _archive is null) return;
        var verb = restore ? "还原" : "归档";
        if (Storage.IsGameRunning())
        {
            MessageBox.Show(this, "请先退出《杀戮尖塔 2》，再移动战绩。", verb, MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }
        var storage = new Storage(_saveRoot, _archive);
        TransferItem[] plan;
        try { plan = storage.Plan(selected, restore, (int)_keep.Value); }
        catch (Exception error) when (Storage.IsFileError(error))
        {
            MessageBox.Show(this, error.Message, verb, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }
        if (plan.Length == 0)
        {
            MessageBox.Show(this, "所选档位没有需要处理的战绩。", verb);
            return;
        }
        var profileList = string.Join("\n", selected.Select(p => "  · " + p.Label));
        string target = restore ? "游戏原档位" : Path.Combine(_archive, "STS2-RunHistory");
        string cloud = restore ? "" : "\n\n使用 Steam 云同步时，Steam 可能重新下载已移走的战绩。";
        if (MessageBox.Show(this,
            $"将 {verb} {plan.Length:N0} 份历史战绩。\n\n档位：\n{profileList}\n\n目的地：{target}{cloud}",
            $"确认{verb}", MessageBoxButtons.OKCancel, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.OK)
            return;
        SetBusy(true, $"正在{verb}战绩……");
        _transferErrors.Clear();
        TransferResult? result = null;
        try
        {
            var progress = new Progress<string>(message => { if (_busy) _status.Text = message; });
            result = await Task.Run(() => storage.Execute(plan, progress));
            _transferErrors.AddRange(result.Errors);
        }
        catch (Exception error) when (Storage.IsFileError(error)) { _transferErrors.Add(error.Message); }
        finally { SetBusy(false); }
        await Reload();
        string completion = $"{verb}：转移 {result?.Moved ?? 0:N0}，目标已有相同内容 {result?.Identical ?? 0:N0}，问题 {_transferErrors.Count:N0}。";
        _status.Text = completion;
        MessageBox.Show(this, completion + (_transferErrors.Count > 0 ? "\n点「查看问题」查看详情。" : ""),
            verb, MessageBoxButtons.OK, _transferErrors.Count > 0 ? MessageBoxIcon.Warning : MessageBoxIcon.Information);
    }

    private void SetBusy(bool active, string? message = null)
    {
        _busy = active;
        if (message is not null) _status.Text = message;
        UpdateButtons();
    }

    private void UpdateButtons()
    {
        _pick.Enabled = _refresh.Enabled = !_busy;
        _move.Enabled = _restore.Enabled = !_busy && _archive is not null && _profiles.Length != 0;
        _issues.Enabled = !_busy && (_snapshot.Errors.Length + _transferErrors.Count > 0);
    }

    private void ShowIssues()
    {
        using var form = new Form { Text = "战绩读取与转移问题", StartPosition = FormStartPosition.CenterParent, ClientSize = new Size(810, 380), Font = Font };
        form.Controls.Add(new TextBox { Dock = DockStyle.Fill, Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Both,
            WordWrap = false, Lines = _transferErrors.Concat(_snapshot.Errors).ToArray() });
        form.ShowDialog(this);
    }

    private void OpenRun()
    {
        if (_runs.CurrentRow?.Tag is not RunEntry run) return;
        try
        {
            using var detail = new DetailForm(run, History.Detail(run, _names));
            detail.ShowDialog(this);
        }
        catch (Exception error) when (Storage.IsFileError(error) || error is System.Text.Json.JsonException)
        {
            MessageBox.Show(this, error.Message, "无法读取战绩", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }

    private static string Rate(int wins, int count) => count == 0 ? "—" : (wins / (double)count).ToString("P1");
    private static string AverageDuration(RunEntry[] rows)
    {
        var seconds = rows.Where(r => r.Duration > 0).Select(r => (double)r.Duration).DefaultIfEmpty(0).Average();
        return History.Duration((long)seconds);
    }

    private sealed record Choice(string Key, string Label)
    {
        public override string ToString() => Label;
    }
    private static string Selected(ComboBox box) => (box.SelectedItem as Choice)?.Key ?? "";
    private static void SetOptions(ComboBox box, IEnumerable<Choice> choices, string? selected = null)
    {
        var options = choices.ToArray();
        box.BeginUpdate();
        box.Items.Clear();
        box.Items.AddRange(options);
        box.SelectedIndex = options.Length == 0 ? -1 : Math.Max(0, Array.FindIndex(options, option => option.Key == selected));
        box.EndUpdate();
    }

    internal static Label Label(string text, float size, Color color, bool bold = false) => new()
    {
        Text = text, Font = new Font("Microsoft YaHei UI", size, bold ? FontStyle.Bold : FontStyle.Regular),
        ForeColor = color, TextAlign = ContentAlignment.MiddleLeft
    };

    internal static Label Caption(string text) => new()
    {
        AutoSize = true, Text = text, ForeColor = Muted, Margin = new Padding(3, 10, 5, 0)
    };

    internal static FlowLayoutPanel Row() => new() { Dock = DockStyle.Fill, WrapContents = false, Padding = new Padding(0, 3, 0, 0) };

    internal static ComboBox Combo(int width)
    {
        var box = new ComboBox
        {
            DropDownStyle = ComboBoxStyle.DropDownList, Width = width, Margin = new Padding(3, 6, 7, 0),
            DropDownWidth = Math.Max(width, 230), DrawMode = DrawMode.OwnerDrawFixed
        };
        box.DrawItem += (_, e) =>
        {
            e.DrawBackground();
            if (e.Index >= 0)
            {
                var area = Rectangle.Inflate(e.Bounds, -3, 0);
                bool highlighted = e.State.HasFlag(DrawItemState.Selected);
                TextRenderer.DrawText(e.Graphics, box.GetItemText(box.Items[e.Index]), e.Font ?? box.Font,
                    area, highlighted ? SystemColors.HighlightText : Ink, TextFormatFlags.VerticalCenter |
                    TextFormatFlags.SingleLine | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix);
            }
            e.DrawFocusRectangle();
        };
        return box;
    }

    internal static Button Button(string text, bool main = false) => new()
    {
        Text = text, AutoSize = true, MinimumSize = new Size(88, 34),
        FlatStyle = FlatStyle.Flat, BackColor = main ? Accent : Color.White, ForeColor = main ? Color.White : Ink,
        Margin = new Padding(3, 2, 6, 0)
    };

    internal static DataGridView Grid()
    {
        var grid = new DataGridView
        {
            Dock = DockStyle.Fill, ReadOnly = true, AllowUserToAddRows = false, AllowUserToDeleteRows = false,
            AllowUserToResizeRows = false, BackgroundColor = Color.White, BorderStyle = BorderStyle.None,
            RowHeadersVisible = false, SelectionMode = DataGridViewSelectionMode.FullRowSelect, MultiSelect = false,
            AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill, EnableHeadersVisualStyles = false,
            CellBorderStyle = DataGridViewCellBorderStyle.SingleHorizontal, GridColor = Paper
        };
        grid.ColumnHeadersDefaultCellStyle.BackColor = Color.FromArgb(224, 235, 238);
        grid.ColumnHeadersDefaultCellStyle.ForeColor = Ink;
        grid.ColumnHeadersDefaultCellStyle.SelectionBackColor = grid.ColumnHeadersDefaultCellStyle.BackColor;
        grid.ColumnHeadersDefaultCellStyle.SelectionForeColor = Ink;
        grid.ColumnHeadersHeight = 36;
        grid.ColumnHeadersHeightSizeMode = DataGridViewColumnHeadersHeightSizeMode.DisableResizing;
        grid.DefaultCellStyle.SelectionBackColor = Color.FromArgb(205, 233, 228);
        grid.DefaultCellStyle.SelectionForeColor = Ink;
        grid.AlternatingRowsDefaultCellStyle.BackColor = Color.FromArgb(248, 250, 252);
        grid.RowTemplate.Height = 31;
        return grid;
    }

    internal static void Columns(DataGridView grid, params (string Title, int Weight)[] columns)
    {
        foreach (var (title, weight) in columns)
            grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = title, FillWeight = weight, MinimumWidth = 48 });
    }
}