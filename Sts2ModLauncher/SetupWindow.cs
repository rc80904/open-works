using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;

namespace Sts2ModLauncher;

internal sealed partial class SetupWindow : Window
{
    private readonly string prefix;

    public SetupWindow(string executable)
    {
        prefix = $"\"{executable}\" {SteamGameLaunch.FromSteam} %command%";
        InitializeComponent();
        DesktopUi.UseDarkCaption(this);
        Command.Text = prefix;
    }

    private void OnOptionsChanged(object sender, TextChangedEventArgs args)
    {
        if (Command is null || Feedback is null)
            return;
        string options = ExistingOptions.Text.Trim();
        Command.Text = options.Length == 0 ? prefix : $"{prefix} {options}";
        Feedback.Foreground = (Brush)FindResource("Muted");
        Feedback.Text = "移动程序后，请重新生成启动项。";
    }

    private void OnCopy(object sender, RoutedEventArgs args)
    {
        try
        {
            Clipboard.SetDataObject(Command.Text, copy: true);
            Feedback.Foreground = (Brush)FindResource("Good");
            Feedback.Text = "已复制，可以粘贴到 Steam。";
        }
        catch (ExternalException)
        {
            Command.Focus();
            Command.SelectAll();
            Feedback.Foreground = (Brush)FindResource("Warning");
            Feedback.Text = "剪贴板忙。请按 Ctrl+C 复制已选内容。";
        }
        DesktopUi.FadeIn(Feedback, 0.64, 140);
    }

    private void OnClose(object sender, RoutedEventArgs args) => Close();
}
