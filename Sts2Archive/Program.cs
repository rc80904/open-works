namespace Sts2Archive;

internal static class Program
{
    [STAThread]
    private static void Main(string[] args)
    {
        ApplicationConfiguration.Initialize();
#if DEBUG
        if (args.Length == 2 && args[0] == "--verify")
        {
            Verification.Run(args[1]);
            return;
        }
#endif
        using var instance = new Mutex(true, @"Local\STS2-Run-Archive", out bool first);
        if (!first)
        {
            MessageBox.Show("战绩归档工具已经打开。", "STS2 战绩归档");
            return;
        }
        Application.Run(new MainForm(Storage.GameRoot, Settings.Load(), Settings.Save));
    }
}

internal static class Settings
{
    private static readonly string Pathname = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "STS2-Run-Archive", "archive-folder.txt");

    public static string? Load()
    {
        try
        {
            var value = File.Exists(Pathname) ? File.ReadAllText(Pathname).Trim() : "";
            return value.Length > 0 && Path.IsPathFullyQualified(value) ? value : null;
        }
        catch (Exception error) when (Storage.IsFileError(error)) { return null; }
    }

    public static void Save(string value)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(Pathname)!);
        File.WriteAllText(Pathname, value);
    }
}