namespace Sts2ModLauncher;

internal static class Program
{
    [STAThread]
    private static void Main(string[] args)
    {
        try
        {
            bool showSetup = args.FirstOrDefault() == "--setup";
#if PORTABLE_SETUP
            showSetup |= args.Length == 0;
#endif
            if (showSetup)
            {
                DesktopUi.CreateApplication().Run(new SetupWindow(Environment.ProcessPath!));
                return;
            }

            var steam = SteamInstallation.Find();
            var steamLaunch = args.FirstOrDefault() == SteamGameLaunch.FromSteam
                ? SteamGameLaunch.Parse(steam, args)
                : null;
            if (steamLaunch is { SelectionApplied: true })
            {
                using var game = steamLaunch.Start(vanilla: false);
                game.WaitForExit();
                return;
            }

            using var instance = new Mutex(true, @"Local\Sts2ModLauncher", out bool first);
            if (!first)
                return;

            // Steam can attach its game overlay to a hardware-accelerated WPF window started by Steam.
            // Software rendering is process-local; the game starts in a separate process.
            if (steamLaunch is not null)
                System.Windows.Media.RenderOptions.ProcessRenderMode = System.Windows.Interop.RenderMode.SoftwareOnly;

            var app = DesktopUi.CreateApplication();
            var window = new MainWindow(steam, steamLaunch: steamLaunch);
            app.Run(window);
            using var gameProcess = window.GetGameProcess();
            gameProcess?.WaitForExit();
        }
        catch (Exception error)
        {
            System.Windows.MessageBox.Show(error.Message, "STS2 Mod 启动器", System.Windows.MessageBoxButton.OK,
                System.Windows.MessageBoxImage.Error);
        }
    }
}
