using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;

namespace Sts2ModLauncher;

internal sealed partial class MainWindow
{
    private const string AllFolders = "全部";
    private const string Unfiled = "未分类";
    private readonly PresetStore folderStore = new(Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Sts2ModLauncher", "folders"), "文件夹");
    private SortedDictionary<string, string[]>? folders;
    private readonly Dictionary<string, string> folderById = new(StringComparer.Ordinal);
    private string? selectedFolder;
    private ModChoice? pressedMod;
    private Point pressPoint;
    private bool draggingMods;
    private string? dropTarget;

    private (SortedDictionary<string, string[]>? Data, string? Error) ReadFolders(string? user)
    {
        if (user is null)
            return (null, null);
        try
        {
            var data = folderStore.Read(user);
            var ids = new HashSet<string>(StringComparer.Ordinal);
            foreach (var (name, members) in data)
                if (name is AllFolders or Unfiled || members.Any(id => string.IsNullOrEmpty(id) || !ids.Add(id)))
                    throw new InvalidDataException("文件夹名称或 Mod 归属无效。");
            return (data, null);
        }
        catch (Exception error)
        {
            return (null, error.Message);
        }
    }

    private string FolderOf(ModChoice mod) => folderById.GetValueOrDefault(mod.Id, Unfiled);

    private void UpdateFolders()
    {
        folderById.Clear();
        FolderTabs.Children.Clear();
        if (folders is null || (selectedFolder is not null and not Unfiled && !folders.ContainsKey(selectedFolder)))
            selectedFolder = null;
        RenameFolder.IsEnabled = DeleteFolder.IsEnabled = selectedFolder is not null and not Unfiled;
        if (folders is null)
        {
            FolderTabs.Children.Add(new TextBlock { Text = "文件夹不可用", VerticalAlignment = VerticalAlignment.Center });
            return;
        }

        foreach (var (name, members) in folders)
            foreach (var id in members)
                folderById.Add(id, name);

        var counts = choices.GroupBy(FolderOf).ToDictionary(group => group.Key, group => group.Count());
        AddFolderTab(null, choices.Count);
        AddFolderTab(Unfiled, counts.GetValueOrDefault(Unfiled));
        foreach (var name in folders.Keys)
            AddFolderTab(name, counts.GetValueOrDefault(name));
    }

    private void AddFolderTab(string? name, int count)
    {
        var label = name ?? AllFolders;
        var content = new StackPanel { Orientation = Orientation.Horizontal };
        if (name is not null and not Unfiled)
            content.Children.Add(new System.Windows.Shapes.Path
            {
                Data = Geometry.Parse("M1,4 Q1,2 3,2 H6 L8,4 H14 Q16,4 16,6 V12 Q16,14 14,14 H3 Q1,14 1,12 Z M1,6 H16"),
                Stroke = (Brush)FindResource("Accent"), StrokeThickness = 1.3, StrokeLineJoin = PenLineJoin.Round,
                VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 6, 0)
            });
        content.Children.Add(new TextBlock { Text = label, MaxWidth = 125, TextTrimming = TextTrimming.CharacterEllipsis });
        content.Children.Add(new TextBlock
        {
            Text = count.ToString(), Margin = new Thickness(7, 0, 0, 0), Opacity = 0.78
        });
        var tab = new Button
        {
            Content = content, Margin = new Thickness(0, 2, 6, 2), Padding = new Thickness(10, 0, 10, 0),
            Height = 32, AllowDrop = name != null, Tag = name,
            ToolTip = name is null ? "显示所有 Mod" : $"将 Mod 拖到「{label}」 · Ctrl 或 Shift 多选"
        };
        System.Windows.Automation.AutomationProperties.SetName(tab, label);
        tab.SetResourceReference(StyleProperty, "GhostButton");
        if (name == selectedFolder)
        {
            tab.SetResourceReference(BackgroundProperty, "AccentSurface");
            tab.SetResourceReference(ForegroundProperty, "Accent");
        }
        tab.Click += (_, _) =>
        {
            selectedFolder = name;
            UpdateFolders();
            RefreshView();
            RevealFolder(name);
        };
        tab.DragOver += (_, e) =>
        {
            if (!draggingMods)
                return;
            e.Handled = true;
            e.Effects = DragDropEffects.Move;
            tab.SetResourceReference(BorderBrushProperty, "Accent");
        };
        tab.DragLeave += (_, _) => tab.ClearValue(BorderBrushProperty);
        tab.Drop += (_, e) =>
        {
            tab.ClearValue(BorderBrushProperty);
            if (!draggingMods)
                return;
            dropTarget = name;
            e.Effects = DragDropEffects.Move;
            e.Handled = true;
        };
        FolderTabs.Children.Add(tab);
    }

    private void RevealFolder(string? name)
    {
        FolderScroll.UpdateLayout();
        FolderTabs.Children.OfType<Button>().FirstOrDefault(tab => Equals(tab.Tag, name))?.BringIntoView();
    }

    private void OnFolderWheel(object sender, MouseWheelEventArgs e)
    {
        FolderScroll.ScrollToHorizontalOffset(FolderScroll.HorizontalOffset - e.Delta);
        e.Handled = true;
    }

    private void OnFolderScroll(object sender, DragEventArgs e)
    {
        if (!draggingMods)
            return;
        double x = e.GetPosition(FolderScroll).X;
        if (x < 18)
            FolderScroll.LineLeft();
        else if (x > FolderScroll.ActualWidth - 18)
            FolderScroll.LineRight();
    }

    private void SaveFolders(SortedDictionary<string, string[]> updated, string? selection, string message)
    {
        if (account is null || !FolderBar.IsEnabled)
            return;
        try
        {
            folderStore.Write(account, updated);
        }
        catch (Exception error)
        {
            DesktopUi.ShowDialog(this, "无法保存文件夹", error.Message);
            return;
        }
        folders = updated;
        selectedFolder = selection;
        UpdateFolders();
        RefreshView();
        ShowFeedback(message);
    }

    private void OnNewFolder(object sender, RoutedEventArgs e) => EditFolder(null);
    private void OnRenameFolder(object sender, RoutedEventArgs e) => EditFolder(selectedFolder);

    private void EditFolder(string? previous)
    {
        if (folders is null)
            return;
        var input = new TextBox { Text = previous ?? "", MaxLength = 32 };
        string? Validate(string value)
        {
            if (value.Length == 0)
                return "请输入文件夹名称。";
            if (value is AllFolders or Unfiled || (folders.ContainsKey(value) &&
                !string.Equals(value, previous, StringComparison.OrdinalIgnoreCase)))
                return "名称已使用，请换一个名称。";
            return null;
        }
        if (!DesktopUi.ShowDialog(this, previous is null ? "新建文件夹" : "重命名文件夹",
            "输入文件夹名称，最多 32 个字符。", previous is null ? "创建" : "保存", input, Validate))
            return;
        var name = input.Text.Trim();
        var updated = new SortedDictionary<string, string[]>(folders, folders.Comparer);
        var members = previous is null ? [] : updated[previous];
        if (previous != null)
            updated.Remove(previous);
        updated.Add(name, members);
        SaveFolders(updated, previous is null ? selectedFolder : name,
            previous is null ? $"已创建「{name}」，将 Mod 拖到上方文件夹即可分类。" : $"已重命名为「{name}」。");
        RevealFolder(name);
    }

    private void OnDeleteFolder(object sender, RoutedEventArgs e)
    {
        if (folders is null || selectedFolder is null or Unfiled ||
            !DesktopUi.ShowDialog(this, "删除文件夹", $"删除「{selectedFolder}」？其中的 Mod 将回到「未分类」，所有文件和勾选都会保留。", "删除"))
            return;
        var updated = new SortedDictionary<string, string[]>(folders, folders.Comparer);
        updated.Remove(selectedFolder);
        SaveFolders(updated, null, $"已删除「{selectedFolder}」。");
        RevealFolder(null);
    }

    private void OnRowDown(object sender, MouseButtonEventArgs e)
    {
        pressedMod = null;
        if (!FolderBar.IsEnabled || Keyboard.Modifiers != ModifierKeys.None ||
            ItemsControl.ContainerFromElement(ModGrid, (DependencyObject)e.OriginalSource) is not DataGridRow row)
            return;
        for (var source = e.OriginalSource as Visual; source != null && source != row;
            source = VisualTreeHelper.GetParent(source) as Visual)
            if (source is DataGridCell cell && cell.Column == ModGrid.Columns[0])
                return;

        pressedMod = (ModChoice)row.Item;
        pressPoint = e.GetPosition(ModGrid);
        // Delay collapsing a multi-selection until release so the whole selection can be dragged.
        if (row.IsSelected && ModGrid.SelectedItems.Count > 1)
        {
            ModGrid.CaptureMouse();
            e.Handled = true;
        }
    }

    private void OnRowUp(object sender, MouseButtonEventArgs e)
    {
        if (pressedMod != null && ModGrid.IsMouseCaptured && ModGrid.SelectedItems.Count > 1)
        {
            ModGrid.ReleaseMouseCapture();
            ModGrid.SelectedItem = pressedMod;
        }
        pressedMod = null;
    }

    private void OnRowMove(object sender, MouseEventArgs e)
    {
        if (e.LeftButton != MouseButtonState.Pressed)
            pressedMod = null;
        if (pressedMod is null || !FolderBar.IsEnabled)
            return;
        var delta = e.GetPosition(ModGrid) - pressPoint;
        if (Math.Abs(delta.X) < SystemParameters.MinimumHorizontalDragDistance &&
            Math.Abs(delta.Y) < SystemParameters.MinimumVerticalDragDistance)
            return;

        var mod = pressedMod;
        pressedMod = null;
        ModGrid.ReleaseMouseCapture();
        var ids = ModGrid.SelectedItems.Cast<ModChoice>().Select(item => item.Id).ToHashSet(StringComparer.Ordinal);
        if (!ids.Contains(mod.Id))
            ids = [mod.Id];
        draggingMods = true;
        dropTarget = null;
        try
        {
            DragDrop.DoDragDrop(ModGrid, new DataObject("Sts2ModLauncher.ModSelection", "internal"), DragDropEffects.Move);
        }
        finally
        {
            draggingMods = false;
        }
        if (dropTarget != null)
            MoveToFolder(ids, dropTarget);
    }

    private void MoveToFolder(HashSet<string> ids, string target)
    {
        if (folders is null || (target != Unfiled && !folders.ContainsKey(target)))
            return;
        ids.RemoveWhere(id => folderById.GetValueOrDefault(id, Unfiled) == target);
        if (ids.Count == 0)
        {
            ShowFeedback($"选中的 Mod 已在「{target}」。");
            return;
        }
        var updated = new SortedDictionary<string, string[]>(folders.Comparer);
        foreach (var (name, members) in folders)
            updated[name] = name == target ? [.. members, .. ids] : members.Where(id => !ids.Contains(id)).ToArray();
        SaveFolders(updated, selectedFolder, $"已将 {ids.Count} 项移至「{target}」。");
    }
}
