using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

internal sealed class ExitGuard : NativeWindow
{
    const int QueryEnd = 0x11, End = 0x16, CloseApp = 1;
    static readonly string ClientDir = Environment.GetEnvironmentVariable("CLOUD_CLIENT_DIR") ?? @"C:\0dcloud";
    const string Marker = "graceful_exit.flag";
    const string Instance = @"Local\0dcloud.ExitGuard.1";
    readonly Action onEnd;
    bool handled;

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool SetProcessShutdownParameters(uint level, uint flags);

    [DllImport("kernel32.dll")]
    static extern bool GetProcessShutdownParameters(out uint level, out uint flags);

    ExitGuard(Action callback)
    {
        onEnd = callback;
        CreateHandle(new CreateParams { Caption = "0dcloud ExitGuard", Style = unchecked((int)0x80000000) });
    }

    static void Record(string message)
    {
        try
        {
            string folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "0dcloudExitGuard");
            Directory.CreateDirectory(folder);
            string path = Path.Combine(folder, "events.log");
            bool append = !File.Exists(path) || new FileInfo(path).Length <= 65536;
            if (!append) File.Copy(path, path + ".old", true);
            using (var writer = new StreamWriter(path, append, Encoding.UTF8))
                writer.WriteLine(DateTime.Now.ToString("s") + " " + message);
        }
        catch (Exception) { }
    }

    static bool Running(int session)
    {
        bool active = false;
        foreach (Process proc in Process.GetProcessesByName("0dcloud"))
        {
            using (proc)
            {
                try { if (proc.SessionId == session) active = true; }
                catch (InvalidOperationException) { }
            }
        }
        return active;
    }

    static string Request(string directory, Func<bool> running, int limit)
    {
        if (!running()) return "not-running";
        var folder = new DirectoryInfo(directory);
        if (!folder.Exists || (folder.Attributes & FileAttributes.ReparsePoint) != 0) return "unsupported-directory";
        string path = Path.Combine(directory, Marker);
        if (File.Exists(path)) return "existing-request";
        string text = "graceful exit requested by ExitGuard at " + DateTime.Now.ToString("s") + " " + Guid.NewGuid().ToString("N");
        byte[] token = Encoding.ASCII.GetBytes(text);
        var timer = Stopwatch.StartNew();
        bool created = false;
        try
        {
            using (var stream = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                created = true;
                stream.Write(token, 0, token.Length);
            }
            while (timer.ElapsedMilliseconds < limit)
            {
                if (!running()) return "client-exited " + timer.ElapsedMilliseconds + "ms";
                Thread.Sleep(80);
            }
            return File.Exists(path) ? "unconfirmed-timeout" : "marker-consumed-exit-unconfirmed";
        }
        finally
        {
            if (created && File.Exists(path))
            {
                var info = new FileInfo(path);
                if ((info.Attributes & FileAttributes.ReparsePoint) == 0 && info.Length == token.Length &&
                    File.ReadAllText(path, Encoding.ASCII) == text) File.Delete(path);
            }
        }
    }

    static void EndSession()
    {
        string executable = Path.Combine(ClientDir, "0dcloud.exe");
        if (!File.Exists(executable)) return;
        if ((FileVersionInfo.GetVersionInfo(executable).ProductVersion ?? "").Trim() != "2.0.32+2082")
        {
            Record("version-changed: skipped");
            return;
        }
        int session = Process.GetCurrentProcess().SessionId;
        Record(Request(ClientDir, () => Running(session), 2400));
    }

    protected override void WndProc(ref Message message)
    {
        if (message.Msg == QueryEnd)
        {
            message.Result = new IntPtr(1);
            return;
        }
        if (message.Msg == End)
        {
            if (!handled && message.WParam != IntPtr.Zero && (message.LParam.ToInt64() & CloseApp) == 0)
            {
                handled = true;
                try { onEnd(); }
                catch (Exception error) { Record("exit-error " + error.GetType().Name); }
            }
            message.Result = IntPtr.Zero;
            return;
        }
        base.WndProc(ref message);
    }

    static int Simulate()
    {
        string directory = Path.Combine(Path.GetTempPath(), "ExitGuard-test-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(directory);
        string marker = Path.Combine(directory, Marker);
        int calls = 0;
        var guard = new ExitGuard(() => calls++);
        try
        {
            uint level, flags;
            if (!GetProcessShutdownParameters(out level, out flags) || level != 0x380) return 10;
            var query = Message.Create(guard.Handle, QueryEnd, IntPtr.Zero, IntPtr.Zero);
            guard.WndProc(ref query);
            var cancel = Message.Create(guard.Handle, End, IntPtr.Zero, IntPtr.Zero);
            guard.WndProc(ref cancel);
            var appClose = Message.Create(guard.Handle, End, new IntPtr(1), new IntPtr(1));
            guard.WndProc(ref appClose);
            if (query.Result.ToInt64() != 1 || calls != 0) return 11;
            var confirmed = Message.Create(guard.Handle, End, new IntPtr(1), IntPtr.Zero);
            guard.WndProc(ref confirmed);
            guard.WndProc(ref confirmed);
            if (calls != 1) return 12;
            if (Request(directory, () => false, 200) != "not-running" || File.Exists(marker)) return 13;
            File.WriteAllText(marker, "installer");
            if (Request(directory, () => true, 200) != "existing-request" || File.ReadAllText(marker) != "installer") return 14;
            File.Delete(marker);
            if (Request(directory, () => true, 200) != "unconfirmed-timeout" || File.Exists(marker)) return 15;
            var watcher = new Thread(() => { Thread.Sleep(50); File.Delete(marker); });
            bool saw = false;
            string status = Request(directory, () => {
                if (!saw && File.Exists(marker))
                {
                    saw = true;
                    watcher.Start();
                }
                return !saw || File.Exists(marker);
            }, 1600);
            if (saw) watcher.Join();
            return status.StartsWith("client-exited") && !File.Exists(marker) ? 0 : 16;
        }
        finally
        {
            guard.DestroyHandle();
            if (File.Exists(marker)) File.Delete(marker);
            Directory.Delete(directory);
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        if (!SetProcessShutdownParameters(0x380, 0)) return 2;
        if (args.Length > 0) return args[0] == "--self-test" ? Simulate() : 3;
        bool first;
        using (var single = new Mutex(true, Instance, out first))
        {
            if (!first) return 0;
            var guard = new ExitGuard(EndSession);
            Record("ready 1.0.0");
            Application.Run();
            GC.KeepAlive(guard);
        }
        return 0;
    }
}
