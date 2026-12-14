using System.IO;
using System.ComponentModel;
using System.Diagnostics;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using System.Windows.Input;
using System.Windows.Threading;

namespace Sts2ModLauncher;

internal sealed partial class MainWindow : Window, INotifyPropertyChanged
{
    private readonly SteamInstallation steam;
    private readonly SteamGameLaunch? steamLaunch;
    private readonly PresetStore presetStore;
    private readonly DispatcherTimer filterTimer;
    private readonly DispatcherTimer feedbackTimer;
    private IReadOnlyList<ModChoice> choices = [];
    private ICollectionView? view;
    private GameSettings? settings;
    private SortedDictionary<string, string[]>? presets;
    private string? account;
    private string? activePreset;
    private HashSet<string>? activePresetMods;
    private string feedback = "";
    private bool feedbackIsWarning;
    private string query = "";
    private FilterMode filter;
    private ModChoice? detailMod;
    private Process? gameProcess;
    private bool refreshing;
    private bool changingChecks;
    private bool scanning;
    private bool launching;
    private bool closed;
    private bool scanFailed;

    private enum FilterMode { All, Enabled, Disabled, Local, Workshop, Both }

    public event PropertyChangedEventHandler? PropertyChanged;
    public bool CanChangeMods => settings is not null && !scanning && !launching;
    internal Process? GetGameProcess() => gameProcess;

    public MainWindow(SteamInstallation steam, PresetStore? presetStore = null, SteamGameLaunch? steamLaunch = null)
    {
        this.steam = steam;
        this.steamLaunch = steamLaunch;
        this.presetStore = presetStore ?? new PresetStore(Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Sts2ModLauncher", "presets"));

        filterTimer = new DispatcherTimer(DispatcherPriority.Background) { Interval = TimeSpan.FromMilliseconds(65) };
        filterTimer.Tick += (_, _) => { filterTimer.Stop(); RefreshView(); };
        feedbackTimer = new DispatcherTimer(DispatcherPriority.Background) { Interval = TimeSpan.FromSeconds(5) };
        feedbackTimer.Tick += (_, _) =>
        {
            feedbackTimer.Stop();
            feedback = "";
            UpdateStatus();
            DesktopUi.FadeIn(Status, 0.74, 120);
        };

        InitializeComponent();
        DesktopUi.UseDarkCaption(this);
        Width = Math.Min(Width, Math.Max(MinWidth, SystemParameters.WorkArea.Width - 32));
        Height = Math.Min(Height, Math.Max(MinHeight, SystemParameters.WorkArea.Height - 32));
        DataContext = this;
        Filter.SelectedIndex = 0;
        Preset.AddHandler(TextBox.TextChangedEvent, new TextChangedEventHandler((_, _) => UpdatePresetControls()));
        Loaded += OnFirstLoad;
        Closing += (_, args) => args.Cancel = launching;
        Closed += (_, _) =>
        {
            closed = true;
            filterTimer.Stop();
            feedbackTimer.Stop();
        };
        UpdateStatus();
    }

    private async void OnFirstLoad(object sender, RoutedEventArgs args)
    {
        Loaded -= OnFirstLoad;
        await Reload(reportSuccess: false);
    }

    private async Task Reload(string? actualAccount = null, bool reportSuccess = true)
    {
        if (scanning)
            return;

        scanning = true;
        scanFailed = false;
        UpdateStatus();
        try
        {
            var snapshot = await Task.Run(() =>
            {
                string? currentAccount = actualAccount ?? steam.PreviewAccount();
                var currentSettings = currentAccount is null ? null : GameSettings.Read(SteamInstallation.SettingsPath(currentAccount));
                var mods = ModCatalog.Scan(steam, currentSettings);

                SortedDictionary<string, string[]>? currentPresets = null;
                string? presetError = null;
                try
                {
                    if (currentAccount is not null)
                        currentPresets = presetStore.Read(currentAccount);
                }
                catch (Exception error)
                {
                    presetError = error.Message;
                }

                var folderData = ReadFolders(currentAccount);
                return (currentAccount, currentSettings, mods, currentPresets, presetError, folderData);
            });
            if (closed)
                return;

            var selectedId = (ModGrid.SelectedItem as ModChoice)?.Id;
            var savedSort = view?.SortDescriptions.ToArray()
                ?? [new SortDescription(nameof(ModChoice.Label), ListSortDirection.Ascending)];
            foreach (var choice in choices)
                choice.PropertyChanged -= OnChoiceChanged;

            if (account != snapshot.currentAccount)
                selectedFolder = null;
            account = snapshot.currentAccount;
            settings = snapshot.currentSettings;
            choices = snapshot.mods;
            folders = snapshot.folderData.Data;
            UpdateFolders();
            presets = snapshot.currentPresets;
            activePreset = null;
            activePresetMods = null;
            foreach (var choice in choices)
                choice.PropertyChanged += OnChoiceChanged;
            view = CollectionViewSource.GetDefaultView(choices);
            using (view.DeferRefresh())
            {
                view.Filter = MatchesFilter;
                foreach (var sort in savedSort)
                    view.SortDescriptions.Add(sort);
            }

            ModGrid.ItemsSource = view;
            foreach (var column in ModGrid.Columns)
                column.SortDirection = savedSort.Where(sort => sort.PropertyName == column.SortMemberPath)
                    .Select(sort => (ListSortDirection?)sort.Direction).FirstOrDefault();
            var selected = choices.FirstOrDefault(choice => choice.Id == selectedId && view.Contains(choice));
            ModGrid.SelectedItem = selected ?? view.Cast<ModChoice>().FirstOrDefault();
            UpdateDetails();
            UpdatePresetNames("");

            if (snapshot.folderData.Error is not null)
                ShowFeedback($"文件夹读取失败：{snapshot.folderData.Error}", warning: true, persistent: true);
            else if (snapshot.presetError is not null)
                ShowFeedback($"预设读取失败：{snapshot.presetError}", warning: true, persistent: true);
            else if (reportSuccess)
                ShowFeedback($"扫描完成 · 找到 {choices.Count} 项，已重新读取游戏勾选。");
        }
        catch (Exception error)
        {
            if (closed)
                return;
            scanFailed = true;
            ShowFeedback("扫描失败。请检查游戏文件后重新扫描。", warning: true, persistent: true);
            DesktopUi.ShowDialog(this, "扫描失败", error.Message);
        }
        finally
        {
            scanning = false;
            if (!closed)
                UpdateStatus();
        }
    }

    private bool MatchesFilter(object item)
    {
        var mod = (ModChoice)item;
        if (selectedFolder != null && FolderOf(mod) != selectedFolder)
            return false;
        bool matchesSource = filter switch
        {
            FilterMode.Enabled => mod.Checked,
            FilterMode.Disabled => !mod.Checked,
            FilterMode.Local => mod.HasLocalSource,
            FilterMode.Workshop => mod.HasWorkshopSource,
            FilterMode.Both => mod.HasBothSources,
            _ => true
        };

        return matchesSource && (query.Length == 0
            || mod.Label.Contains(query, StringComparison.OrdinalIgnoreCase)
            || mod.Id.Contains(query, StringComparison.OrdinalIgnoreCase)
            || mod.Description.Contains(query, StringComparison.OrdinalIgnoreCase)
            || mod.SourceLabel.Contains(query, StringComparison.OrdinalIgnoreCase));
    }

    private void OnSearchChanged(object sender, TextChangedEventArgs args)
    {
        SearchHint.Visibility = Search.Text.Length == 0 ? Visibility.Visible : Visibility.Collapsed;
        query = Search.Text.Trim();
        if (view is not null)
            ScheduleRefresh();
    }

    private void OnFilterChanged(object sender, SelectionChangedEventArgs args)
    {
        filter = (FilterMode)Math.Max(0, Filter.SelectedIndex);
        RefreshView();
    }

    private void ScheduleRefresh()
    {
        filterTimer.Stop();
        filterTimer.Start();
    }

    private void RefreshView()
    {
        filterTimer.Stop();
        if (view is null)
            return;

        var selected = ModGrid.SelectedItems.Cast<ModChoice>().ToArray();
        refreshing = true;
        try
        {
            view.Refresh();
            foreach (var mod in selected)
                if (view.Contains(mod) && !ModGrid.SelectedItems.Contains(mod))
                    ModGrid.SelectedItems.Add(mod);
            if (ModGrid.SelectedItems.Count == 0 && view.Cast<ModChoice>().FirstOrDefault() is { } first)
                ModGrid.SelectedItem = first;
        }
        finally
        {
            refreshing = false;
        }
        UpdateDetails();
        UpdateStatus();
    }

    private void OnSelectionChanged(object sender, SelectionChangedEventArgs args)
    {
        if (!refreshing)
            UpdateDetails();
    }

    private void UpdateDetails()
    {
        var mod = ModGrid.SelectedItem as ModChoice;
        DetailFolder.Text = mod is null || folders is null ? "" : $"文件夹 · {FolderOf(mod)}";
        if (ReferenceEquals(mod, detailMod))
            return;
        detailMod = mod;
        DetailEmpty.Visibility = mod is null ? Visibility.Visible : Visibility.Collapsed;
        DetailPane.Visibility = mod is null ? Visibility.Collapsed : Visibility.Visible;
        DetailPane.DataContext = mod;
        if (mod is not null)
        {
            DetailPane.ScrollToTop();
            DesktopUi.FadeIn(DetailPane, 0.68, 140);
        }
    }

    private void OnChoiceChanged(object? sender, PropertyChangedEventArgs args)
    {
        if (changingChecks)
            return;
        if (filter is FilterMode.Enabled or FilterMode.Disabled)
            ScheduleRefresh();
        UpdateStatus();
    }

    private void SetVisible(bool enabled)
    {
        if (!CanChangeMods || view is null)
            return;
        if (filterTimer.IsEnabled)
            RefreshView();
        SetChecks(view.Cast<ModChoice>().ToArray(), enabled);
    }

    private void SetChecks(IReadOnlyList<ModChoice> mods, bool enabled)
    {
        changingChecks = true;
        int changed = 0;
        try
        {
            foreach (var mod in mods)
            {
                if (mod.Checked == enabled)
                    continue;
                mod.Checked = enabled;
                changed++;
            }
        }
        finally
        {
            changingChecks = false;
        }
        if (filter is FilterMode.Enabled or FilterMode.Disabled)
            RefreshView();
        ShowFeedback(changed == 0 ? "当前勾选已符合所选操作。"
            : enabled ? $"已勾选 {changed} 项。" : $"已取消勾选 {changed} 项。");
    }

    private void UpdatePresetNames(string name)
    {
        Preset.ItemsSource = presets?.Keys.ToArray();
        Preset.Text = name;
        UpdatePresetControls();
    }

    private void UpdatePresetControls()
    {
        if (PresetHint is null || Save is null || Apply is null)
            return;
        string name = Preset.Text.Trim();
        PresetHint.Visibility = Preset.Text.Length == 0 ? Visibility.Visible : Visibility.Collapsed;
        Preset.IsEnabled = CanChangeMods && presets is not null;
        Save.IsEnabled = Preset.IsEnabled && name.Length is > 0 and <= 48;
        Apply.IsEnabled = Preset.IsEnabled && presets?.ContainsKey(name) == true;
    }

    private void SavePreset()
    {
        string name = Preset.Text.Trim();
        if (!CanChangeMods || presets is null || account is null || name.Length is 0 or > 48)
            return;
        if (presets.ContainsKey(name) && !DesktopUi.ShowDialog(this, "覆盖预设", $"用当前勾选替换「{name}」？", "覆盖"))
            return;

        var updated = new SortedDictionary<string, string[]>(presets, presets.Comparer)
        {
            [name] = choices.Where(mod => mod.Checked).Select(mod => mod.Id).ToArray()
        };
        try
        {
            presetStore.Write(account, updated);
            presets = updated;
            activePreset = name;
            activePresetMods = updated[name].ToHashSet(StringComparer.Ordinal);
            UpdatePresetNames(name);
            ShowFeedback($"已保存预设「{name}」。");
        }
        catch (Exception error)
        {
            DesktopUi.ShowDialog(this, "无法保存预设", error.Message);
        }
    }

    private void ApplyPreset()
    {
        string name = Preset.Text.Trim();
        if (!CanChangeMods || presets is null || !presets.TryGetValue(name, out var ids))
            return;

        var remaining = ids.ToHashSet(StringComparer.Ordinal);
        changingChecks = true;
        try
        {
            foreach (var mod in choices)
                mod.Checked = remaining.Remove(mod.Id);
        }
        finally
        {
            changingChecks = false;
        }

        activePreset = name;
        activePresetMods = ids.ToHashSet(StringComparer.Ordinal);
        if (filter is FilterMode.Enabled or FilterMode.Disabled)
            RefreshView();
        string message = $"已应用预设「{name}」。";
        if (remaining.Count > 0)
            message += $"其中 {remaining.Count} 项当前未安装。";
        ShowFeedback(message, warning: remaining.Count > 0);
    }

    private void ShowFeedback(string message, bool warning = false, bool persistent = false)
    {
        feedback = message;
        feedbackIsWarning = warning;
        feedbackTimer.Stop();
        if (!persistent)
            feedbackTimer.Start();
        UpdateStatus();
        DesktopUi.FadeIn(Status, 0.62, 150);
    }

    private void UpdateStatus()
    {
        int enabled = choices.Count(mod => mod.Checked);
        int visible = ModGrid.Items.Count;
        bool busy = scanning || launching;
        bool canChange = CanChangeMods;
        Totals.Text = $"{enabled} / {choices.Count} 已勾选";
        bool presetChanged = activePresetMods is not null && choices.Any(mod => mod.Checked != activePresetMods.Contains(mod.Id));
        ActivePreset.Text = activePreset is null ? "" : $"预设 · {activePreset}{(presetChanged ? "（已修改）" : "")}";
        ResultCount.Text = $"{visible} 项";
        string status = launching ? "正在准备启动，正在连接 Steam…"
            : scanning ? "正在扫描本地 Mod 和创意工坊…"
            : feedback.Length > 0 ? feedback
            : settings is null && !scanFailed ? "先启动一次游戏，生成当前 Steam 账号的设置。"
            : visible != choices.Count ? $"当前显示 {visible} / {choices.Count} 项。"
            : "Ctrl+F 搜索  ·  F5 扫描  ·  空格切换勾选";
        Status.Foreground = (System.Windows.Media.Brush)FindResource(busy || feedback.Length == 0 ? "Muted" : feedbackIsWarning ? "Warning" : "Accent");
        Status.Text = status;

        bool empty = visible == 0;
        EmptyPanel.Visibility = empty ? Visibility.Visible : Visibility.Collapsed;
        EmptyTitle.Text = scanning ? "正在读取 Mod" : scanFailed ? "未能读取 Mod" : choices.Count == 0 ? "没有找到 Mod" : "没有匹配的 Mod";
        EmptyHint.Text = scanning ? "正在读取已安装的清单。"
            : scanFailed ? "可以重新扫描以重试。"
            : choices.Count == 0 ? "安装本地 Mod 或订阅创意工坊后，重新扫描。"
            : selectedFolder != null && !choices.Any(mod => FolderOf(mod) == selectedFolder)
                ? "切回「全部」，将 Mod 拖到上方的文件夹。"
                : "更换关键词，或将筛选切回「全部 Mod」。";

        BusyBar.Visibility = busy ? Visibility.Visible : Visibility.Collapsed;
        BusyBar.IsIndeterminate = busy && SystemParameters.ClientAreaAnimation;
        BusyBar.Value = busy ? 42 : 0;
        ScanText.Text = scanning ? "扫描中…" : "重新扫描";
        Start.Content = launching ? "启动中…" : settings is null ? "直接启动游戏" : "按勾选启动";
        Search.IsEnabled = !launching;
        Filter.IsEnabled = !launching;
        Rescan.IsEnabled = !busy;
        CheckVisible.IsEnabled = canChange && !empty;
        UncheckVisible.IsEnabled = canChange && !empty;
        Start.IsEnabled = !busy && !scanFailed;
        Vanilla.IsEnabled = !busy;
        Cancel.IsEnabled = !launching;
        FolderBar.IsEnabled = !busy && folders != null && !scanFailed;
        UpdatePresetControls();
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(nameof(CanChangeMods)));
    }

    private async Task Launch(bool vanillaOnly)
    {
        if (launching || scanning || (!vanillaOnly && scanFailed))
            return;
        if (SteamInstallation.GameRunning)
        {
            ShowFeedback("游戏正在运行，退出后即可重新选择。", warning: true);
            return;
        }

        bool launched = false;
        bool settingsSaved = false;
        try
        {
            launching = true;
            UpdateStatus();
            await Dispatcher.Yield(DispatcherPriority.Background);
            if (!vanillaOnly)
            {
                string actualAccount = await steam.WaitForAccount();
                if (actualAccount != account)
                {
                    await Reload(actualAccount, reportSuccess: false);
                    ShowFeedback("已切换至 Steam 当前账号。请确认列表后再启动。", warning: true);
                    return;
                }

                if (SteamInstallation.GameRunning)
                    throw new InvalidOperationException("游戏已经启动。请退出后重新选择。");

                if (settings is not null)
                {
                    if (!ConfirmDependencies())
                        return;
                    settingsSaved = settings.Save(choices);
                }
            }

            if (steamLaunch is not null)
                gameProcess = steamLaunch.Start(vanillaOnly);
            else
                steam.Launch(vanillaOnly);
            launched = true;
        }
        catch (Exception error)
        {
            DesktopUi.ShowDialog(this, "启动失败", error.Message);
        }
        finally
        {
            launching = false;
            if (launched)
                Close();
            else if (settingsSaved)
                await Reload(account, reportSuccess: false);
            else
                UpdateStatus();
        }
    }

    private bool ConfirmDependencies()
    {
        var byId = choices.ToDictionary(mod => mod.Id);
        var missing = new List<string>();
        foreach (var choice in choices.Where(mod => mod.Checked))
        {
            foreach (string id in choice.Dependencies)
            {
                if (byId.TryGetValue(id, out var dependency) && dependency.Checked)
                    continue;
                if (!choice.InitiallyChecked || dependency?.InitiallyChecked == true)
                    missing.Add($"{choice.Label} → {dependency?.Label ?? id}");
            }
        }

        if (missing.Count == 0)
            return true;

        var text = $"游戏可能跳过以下缺少依赖的 Mod。\n\n{string.Join("\n", missing.Take(10))}";
        if (missing.Count > 10)
            text += $"\n另有 {missing.Count - 10} 项";
        return DesktopUi.ShowDialog(this, "部分依赖未勾选", text, "继续启动");
    }

    private async void OnRescan(object sender, RoutedEventArgs args) => await Reload();
    private void OnCheckVisible(object sender, RoutedEventArgs args) => SetVisible(true);
    private void OnUncheckVisible(object sender, RoutedEventArgs args) => SetVisible(false);
    private void OnApplyPreset(object sender, RoutedEventArgs args) => ApplyPreset();
    private void OnSavePreset(object sender, RoutedEventArgs args) => SavePreset();
    private void OnCancel(object sender, RoutedEventArgs args) => Close();
    private async void OnVanilla(object sender, RoutedEventArgs args) => await Launch(vanillaOnly: true);
    private async void OnStart(object sender, RoutedEventArgs args) => await Launch(vanillaOnly: false);

    private async void OnWindowKeyDown(object sender, KeyEventArgs args)
    {
        if (args.Key == Key.F && Keyboard.Modifiers == ModifierKeys.Control && Search.IsEnabled)
        {
            Search.Focus();
            Search.SelectAll();
        }
        else if (args.Key == Key.F5 && Rescan.IsEnabled)
        {
            args.Handled = true;
            await Reload();
        }
        else if (args.Key == Key.Enter && Keyboard.Modifiers == ModifierKeys.Control && Start.IsEnabled)
        {
            args.Handled = true;
            await Launch(vanillaOnly: false);
        }
        else if (args.Key == Key.Escape && !Preset.IsDropDownOpen && !Filter.IsDropDownOpen && Cancel.IsEnabled)
            Close();
        else if (args.Key == Key.Space && ModGrid.IsKeyboardFocusWithin && CanChangeMods
            && ModGrid.SelectedItems.Cast<ModChoice>().ToArray() is { Length: > 0 } selected)
            SetChecks(selected, selected.Any(mod => !mod.Checked));
        else
            return;
        args.Handled = true;
    }
}
