using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media.Animation;

namespace Sts2ModLauncher;

internal static class DesktopUi
{
    public static Application CreateApplication()
    {
        var app = new Application { ShutdownMode = ShutdownMode.OnMainWindowClose };
        app.Resources.MergedDictionaries.Add(new ResourceDictionary
        {
            Source = new Uri("/Sts2ModLauncher;component/Theme.xaml", UriKind.Relative)
        });
        return app;
    }

    public static void UseDarkCaption(Window window)
    {
        window.SourceInitialized += (_, _) =>
        {
            if (SystemParameters.HighContrast)
                return;
            IntPtr handle = new WindowInteropHelper(window).Handle;
            int enabled = 1;
            if (DwmSetWindowAttribute(handle, 20, ref enabled, sizeof(int)) != 0)
                DwmSetWindowAttribute(handle, 19, ref enabled, sizeof(int));
        };
    }

    public static void FadeIn(UIElement element, double from, int duration)
    {
        if (SystemParameters.ClientAreaAnimation)
            element.BeginAnimation(UIElement.OpacityProperty, new DoubleAnimation(from, 1,
                TimeSpan.FromMilliseconds(duration)) { FillBehavior = FillBehavior.Stop });
    }

    public static bool ShowDialog(Window owner, string title, string message, string? confirm = null,
        TextBox? input = null, Func<string, string?>? validate = null)
    {
        var dialog = new Window
        {
            Title = title, Owner = owner, WindowStartupLocation = WindowStartupLocation.CenterOwner,
            ShowInTaskbar = false, ResizeMode = ResizeMode.NoResize, Width = 490,
            SizeToContent = SizeToContent.Height, MaxHeight = Math.Max(320, SystemParameters.WorkArea.Height - 60)
        };
        dialog.SetResourceReference(FrameworkElement.StyleProperty, typeof(Window));
        UseDarkCaption(dialog);

        var layout = new DockPanel { Margin = new Thickness(22) };
        var actions = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 16, 0, 0) };
        DockPanel.SetDock(actions, Dock.Bottom);
        layout.Children.Add(actions);
        var copy = new TextBlock { Text = message, TextWrapping = TextWrapping.Wrap, LineHeight = 21, Margin = new Thickness(0, 0, 9, 0) };
        copy.SetResourceReference(TextBlock.ForegroundProperty, "Secondary");
        var close = new Button { Content = confirm is null ? "确定" : "取消", MinWidth = 80, IsCancel = true, IsDefault = input is null };
        close.Click += (_, _) => dialog.DialogResult = confirm is null;
        actions.Children.Add(close);
        if (confirm is not null)
        {
            var primary = new Button { Content = confirm, MinWidth = 95, Margin = new Thickness(8, 0, 0, 0), Height = 36 };
            primary.SetResourceReference(FrameworkElement.StyleProperty, "PrimaryButton");
            primary.IsDefault = input != null;
            primary.Click += (_, _) =>
            {
                if (input != null && validate?.Invoke(input.Text.Trim()) is string error)
                {
                    copy.Text = error;
                    copy.SetResourceReference(TextBlock.ForegroundProperty, "Warning");
                    input.Focus();
                    return;
                }
                dialog.DialogResult = true;
            };
            actions.Children.Add(primary);
        }

        var heading = new TextBlock { Text = title, FontSize = 21, FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 0, 0, 12) };
        DockPanel.SetDock(heading, Dock.Top);
        layout.Children.Add(heading);
        if (input != null)
        {
            DockPanel.SetDock(input, Dock.Top);
            input.Margin = new Thickness(0, 0, 0, 8);
            layout.Children.Add(input);
        }
        layout.Children.Add(new ScrollViewer { Content = copy, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, MaxHeight = 290 });

        dialog.Content = layout;
        dialog.Loaded += (_, _) =>
        {
            if (input is null)
                close.Focus();
            else
            {
                input.Focus();
                input.SelectAll();
            }
            FadeIn(layout, 0.7, 130);
        };
        return dialog.ShowDialog() == true;
    }

    [DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int size);
}
