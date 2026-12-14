using System.Drawing.Drawing2D;

namespace Sts2Archive;

internal sealed class DetailForm : Form
{
    private readonly RunDetail _detail;
    private readonly ComboBox _player = MainForm.Combo(265);
    private readonly DataGridView _floors = MainForm.Grid();
    private readonly ListBox _deck = new() { Dock = DockStyle.Fill, HorizontalScrollbar = true };
    private readonly ListBox _relics = new() { Dock = DockStyle.Fill, HorizontalScrollbar = true };
    private readonly ListBox _potions = new() { Dock = DockStyle.Fill, HorizontalScrollbar = true };
    private readonly TextBox _events = new() { Dock = DockStyle.Fill, Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical };
    private readonly TextBox _playerId = new() { ReadOnly = true, Width = 169, Margin = new Padding(3, 7, 4, 0) };
    private readonly TextBox _itemInfo = new() { Dock = DockStyle.Fill, Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical };
    private readonly TabControl _tabs = new() { Dock = DockStyle.Fill };
    private readonly FlowLayoutPanel _route = new() { Dock = DockStyle.Fill, AutoScroll = true, FlowDirection = FlowDirection.TopDown, WrapContents = false };
    private readonly DataGridView _upgrades = MainForm.Grid();
    private readonly HpChart _chart = new() { Dock = DockStyle.Fill };

    public DetailForm(RunEntry run, RunDetail detail)
    {
        _detail = detail;
        Text = "单局战绩";
        Font = new Font("Microsoft YaHei UI", 10);
        BackColor = Color.FromArgb(243, 246, 248);
        StartPosition = FormStartPosition.CenterParent;
        ClientSize = new Size(1090, 720);
        MinimumSize = new Size(850, 600);
        AutoScaleMode = AutoScaleMode.Dpi;
        var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 4, Padding = new Padding(12) };
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 38));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 38));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 46));
        layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        var line = MainForm.Label($"{run.Outcome}   ·   {History.ModeName(run.Mode)}   ·   进阶 {run.Ascension}   ·   {History.Duration(run.Duration)}   ·   {run.Start.ToLocalTime():yyyy-MM-dd HH:mm}", 14, Color.FromArgb(29, 46, 63), true);
        line.Dock = DockStyle.Fill;
        layout.Controls.Add(line, 0, 0);

        var info = MainForm.Label($"章节   {ShowList(detail.Acts)}     修饰   {ShowList(detail.Modifiers)}     版本   {detail.Build}", 9, Color.FromArgb(79, 100, 117));
        info.Dock = DockStyle.Fill;
        info.AutoEllipsis = true;
        layout.Controls.Add(info, 0, 1);

        var row = MainForm.Row();
        var seed = new TextBox { Text = run.Seed, ReadOnly = true, Width = 164, Margin = new Padding(3, 7, 4, 0) };
        var copy = MainForm.Button("复制种子");
        copy.Enabled = run.Seed.Length > 0;
        copy.Click += (_, _) =>
        {
            try { Clipboard.SetText(run.Seed); }
            catch (System.Runtime.InteropServices.ExternalException) { seed.SelectAll(); }
        };
        row.Controls.AddRange([MainForm.Caption("玩家"), _player, MainForm.Caption("种子"), seed, copy, MainForm.Caption("玩家 ID"), _playerId]);
        layout.Controls.Add(row, 0, 2);

        var route = new TabPage("逐层记录") { Padding = new Padding(8) };
        var routeLayout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 3 };
        routeLayout.RowStyles.Add(new RowStyle(SizeType.Absolute, 115));
        routeLayout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        routeLayout.RowStyles.Add(new RowStyle(SizeType.Absolute, 112));
        routeLayout.Controls.Add(_chart, 0, 0);
        MainForm.Columns(_floors, ("层", 52), ("幕", 52), ("房间", 100), ("遭遇／事件", 200), ("生命", 70),
            ("金币", 65), ("承伤", 60), ("本层记录", 260));
        routeLayout.Controls.Add(_floors, 0, 1);
        routeLayout.Controls.Add(_events, 0, 2);
        route.Controls.Add(routeLayout);
        _tabs.TabPages.Add(route);

        var routeOverview = new TabPage("路线总览") { Padding = new Padding(8) };
        routeOverview.Controls.Add(_route);
        _tabs.TabPages.Add(routeOverview);

        var upgrades = new TabPage("升级记录") { Padding = new Padding(8) };
        MainForm.Columns(_upgrades, ("层", 60), ("幕", 60), ("房间", 130), ("升级的卡牌", 360));
        upgrades.Controls.Add(_upgrades);
        _tabs.TabPages.Add(upgrades);

        var inventory = new TabPage("最终牌组与物品") { Padding = new Padding(7) };
        var lists = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, RowCount = 2 };
        lists.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        lists.RowStyles.Add(new RowStyle(SizeType.Absolute, 108));
        lists.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 47));
        lists.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 33));
        lists.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 20));
        lists.Controls.Add(ItemList("牌组", _deck), 0, 0);
        lists.Controls.Add(ItemList("遗物", _relics), 1, 0);
        lists.Controls.Add(ItemList("药水", _potions), 2, 0);
        lists.Controls.Add(_itemInfo, 0, 1);
        lists.SetColumnSpan(_itemInfo, 3);
        foreach (var list in new[] { _deck, _relics, _potions })
        {
            list.SelectedIndexChanged += (_, _) => ShowItem(list);
            list.Enter += (_, _) => ShowItem(list);
        }
        inventory.Controls.Add(lists);
        _tabs.TabPages.Add(inventory);
        layout.Controls.Add(_tabs, 0, 3);
        Controls.Add(layout);

        _floors.SelectionChanged += (_, _) =>
        {
            if (_floors.CurrentRow?.Tag is FloorEntry floor)
                ShowFloor(floor);
        };
        _player.SelectedIndexChanged += (_, _) => RenderPlayer();
        _player.Items.AddRange(detail.Players);
        if (_player.Items.Count > 0) _player.SelectedIndex = Math.Max(0, detail.OwnerIndex);
    }

    private static string ShowList(string[] data) => data.Length == 0 ? "—" : string.Join(" / ", data);

    private static GroupBox ItemList(string title, ListBox list)
    {
        var group = new GroupBox { Text = title, Dock = DockStyle.Fill, Padding = new Padding(8) };
        group.Controls.Add(list);
        return group;
    }

    private void RenderPlayer()
    {
        if (_player.SelectedIndex < 0) return;
        var player = _detail.Details[_player.SelectedIndex];
        _playerId.Text = _detail.PlayerIds[_player.SelectedIndex];
        _itemInfo.Clear();
        _upgrades.Rows.Clear();
        SetList(_deck, player.Deck);
        SetList(_relics, player.Relics);
        SetList(_potions, player.Potions);
        _floors.Rows.Clear();
        _events.Clear();
        foreach (var floor in player.Floors)
        {
            string hp = floor.Hp is null ? "—" : $"{floor.Hp} / {floor.MaxHp?.ToString() ?? "?"}";
            int index = _floors.Rows.Add(floor.Floor, floor.Act, floor.Room, floor.Encounter, hp, (object?)floor.Gold ?? "—", (object?)floor.Damage ?? "—", floor.Events);
            _floors.Rows[index].Tag = floor;
            foreach (var card in floor.Upgrades) _upgrades.Rows.Add(floor.Floor, floor.Act, floor.Room, card);
        }
        if (_floors.Rows.Count > 0)
        {
            _floors.CurrentCell = _floors.Rows[0].Cells[0];
            var first = player.Floors[0];
            ShowFloor(first);
        }
        _chart.UpdateFloors(player.Floors);
        if (_route.Controls.Count == 0) BuildRoute(player.Floors);
    }

    private void BuildRoute(FloorEntry[] floors)
    {
        if (floors.Length == 0)
        {
            _route.Controls.Add(MainForm.Caption("这份战绩没有保存逐层路线。"));
            return;
        }
        foreach (var chapter in floors.GroupBy(floor => floor.Act))
        {
            string act = _detail.Acts.ElementAtOrDefault(chapter.Key - 1) ?? "";
            _route.Controls.Add(MainForm.Caption($"第 {chapter.Key} 幕  {act}"));
            var rooms = new FlowLayoutPanel { AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink,
                WrapContents = true, Margin = new Padding(0, 0, 0, 8) };
            void FitRooms() => rooms.MaximumSize = new Size(Math.Max(280, _route.ClientSize.Width - 28), 0);
            _route.Resize += (_, _) => FitRooms();
            FitRooms();
            foreach (var floor in chapter)
            {
                var button = MainForm.Button($"{floor.Floor} · {floor.Room}");
                button.AccessibleDescription = floor.Encounter;
                button.Click += (_, _) =>
                {
                    _tabs.SelectedIndex = 0;
                    _floors.CurrentCell = _floors.Rows.Cast<DataGridViewRow>()
                        .First(row => row.Tag is FloorEntry item && item.Floor == floor.Floor).Cells[0];
                };
                rooms.Controls.Add(button);
            }
            _route.Controls.Add(rooms);
        }
    }

    private void ShowFloor(FloorEntry floor)
    {
        string rooms = floor.Rooms.Length == 0 ? "" : string.Join(Environment.NewLine, floor.Rooms) + Environment.NewLine;
        _events.Text = $"第 {floor.Floor} 层　{floor.Room}\r\n{rooms}{(floor.Events.Length == 0 ? "无额外选择记录" : floor.Events)}";
    }

    private void ShowItem(ListBox list)
    {
        _itemInfo.Text = list.SelectedItem is InventoryEntry entry
            ? string.Join(Environment.NewLine, new[] { entry.Label, entry.Id, entry.Description }.Where(text => text.Length > 0))
            : "";
    }

    private static void SetList(ListBox list, InventoryEntry[] items)
    {
        list.BeginUpdate();
        list.Items.Clear();
        if (items.Length == 0) list.Items.Add("—");
        else list.Items.AddRange(items);
        list.EndUpdate();
    }
}

internal sealed class HpChart : Control
{
    private FloorEntry[] _floors = [];

    public HpChart()
    {
        DoubleBuffered = true;
        BackColor = Color.White;
        AccessibleName = "逐层生命值图";
    }

    public void UpdateFloors(FloorEntry[] floors)
    {
        _floors = floors;
        Invalidate();
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        var graphics = e.Graphics;
        graphics.SmoothingMode = SmoothingMode.AntiAlias;
        using var text = new SolidBrush(Color.FromArgb(68, 87, 99));
        graphics.DrawString("生命值 · 按楼层", Font, text, 9, 4);
        if (_floors.Length == 0 || !_floors.Any(floor => floor.Hp.HasValue))
        {
            graphics.DrawString("本玩家没有逐层生命值记录", Font, text, 9, 36);
            return;
        }

        float left = 45, right = Width - 24, top = 27, bottom = Height - 24;
        if (right <= left || bottom <= top) return;
        int max = Math.Max(1, _floors.Max(floor => Math.Max(floor.Hp ?? 0, floor.MaxHp ?? 0)));
        float X(int floor) => left + (right - left) * floor / Math.Max(_floors.Length - 1, 1);
        float Y(int value) => bottom - (bottom - top) * value / max;
        using var grid = new Pen(Color.FromArgb(219, 229, 232));
        graphics.DrawLine(grid, left, top, right, top);
        graphics.DrawLine(grid, left, bottom, right, bottom);
        graphics.DrawString(max.ToString(), Font, text, 4, top - 7);
        graphics.DrawString("0", Font, text, 12, bottom - 7);
        graphics.DrawString($"第 {_floors.Length - 1} 层", Font, text, Math.Max(left, right - 42), bottom + 2);
        using var hp = new Pen(Color.FromArgb(14, 106, 102), 2) { LineJoin = LineJoin.Round };
        using var dot = new SolidBrush(hp.Color);
        PointF? previous = null;
        foreach (var floor in _floors)
        {
            if (floor.Hp is not int value)
            {
                previous = null;
                continue;
            }
            var point = new PointF(X(floor.Floor), Y(value));
            if (previous is PointF p) graphics.DrawLine(hp, p, point);
            graphics.FillEllipse(dot, point.X - 2, point.Y - 2, 4, 4);
            previous = point;
        }
    }
}