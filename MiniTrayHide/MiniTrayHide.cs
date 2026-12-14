using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using Microsoft.Win32;

namespace MiniTrayHide
{
    internal static class Program
    {
        private const uint NIM_MODIFY = 0x00000001;
        private const uint NIF_STATE = 0x00000008;
        private const uint NIF_GUID = 0x00000020;
        private const uint NIS_HIDDEN = 0x00000001;
        private const uint PROCESS_QUERY_LIMITED_INFORMATION = 0x1000;
        private const int ATTACH_PARENT_PROCESS = -1;
        private static readonly IntPtr HWND_MESSAGE = new IntPtr(-3);

        private const string MutexName = "Local\\MiniTrayHide_Singleton";
        private const string StopEventName = "Local\\MiniTrayHide_Stop";
        private const string RestoreEventName = "Local\\MiniTrayHide_RestoreAndStop";
        private const string RunRegPath = @"Software\Microsoft\Windows\CurrentVersion\Run";
        private const string RunValueName = "MiniTrayHide";
        private const string NotifySettingsRegPath = @"Control Panel\NotifyIconSettings";

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        private struct NOTIFYICONDATAW
        {
            public uint cbSize;
            public IntPtr hWnd;
            public uint uID;
            public uint uFlags;
            public uint uCallbackMessage;
            public IntPtr hIcon;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)]
            public string szTip;
            public uint dwState;
            public uint dwStateMask;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)]
            public string szInfo;
            public uint uTimeoutOrVersion;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 64)]
            public string szInfoTitle;
            public uint dwInfoFlags;
            public Guid guidItem;
            public IntPtr hBalloonIcon;
        }

        private delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

        [DllImport("shell32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool Shell_NotifyIconW(uint dwMessage, ref NOTIFYICONDATAW lpData);

        [DllImport("user32.dll")]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern IntPtr FindWindowW(string lpClassName, string lpWindowName);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern IntPtr FindWindowExW(IntPtr hwndParent, IntPtr hwndChildAfter, string lpszClass, string lpszWindow);

        [DllImport("user32.dll")]
        private static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern IntPtr OpenProcess(uint dwDesiredAccess, [MarshalAs(UnmanagedType.Bool)] bool bInheritHandle, int dwProcessId);

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool QueryFullProcessImageNameW(IntPtr hProcess, uint dwFlags, StringBuilder lpExeName, ref int lpdwSize);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool CloseHandle(IntPtr hObject);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool AttachConsole(int dwProcessId);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool SetProcessWorkingSetSize(IntPtr hProcess, IntPtr dwMinimumWorkingSetSize, IntPtr dwMaximumWorkingSetSize);

        private sealed class NotifyEntry
        {
            public string KeyName;
            public string ExecutablePath;
            public string FileName;
            public bool HasUid;
            public uint Uid;
            public bool HasGuid;
            public Guid IconGuid;
            public string Tooltip;
        }

        private sealed class Rule
        {
            public string Raw;
            public bool IsGuidRule;
            public Guid TargetGuid;
            public string TargetExe; // optional for guid rule, required for exe rule
            public bool IsFullPath;
        }

        private sealed class ProcInfo
        {
            public int Pid;
            public string FullPath;
            public string FileName;
        }

        private sealed class PassResult
        {
            public int MatchedEntries;
            public int SucceededCalls;
            public List<string> Details = new List<string>();
        }

        private static string ExeDir
        {
            get { return AppDomain.CurrentDomain.BaseDirectory; }
        }

        private static string RulesPath
        {
            get { return Path.Combine(ExeDir, "rules.txt"); }
        }

        [STAThread]
        private static int Main(string[] args)
        {
            if (args != null && args.Length > 0)
            {
                AttachConsole(ATTACH_PARENT_PROCESS);
                string cmd = args[0].Trim().ToLowerInvariant();
                if (cmd == "--help" || cmd == "-h" || cmd == "/?")
                {
                    PrintHelp();
                    return 0;
                }
                if (cmd == "--list")
                {
                    ListRunningTrayIcons();
                    return 0;
                }
                if (cmd == "--once")
                {
                    PassResult res = ApplyRules(true, true);
                    PrintPassResult("Hide", res);
                    return 0;
                }
                if (cmd == "--stop")
                {
                    SignalEvent(StopEventName, "stop");
                    return 0;
                }
                if (cmd == "--restore")
                {
                    SignalEvent(RestoreEventName, "restore-and-stop");
                    Thread.Sleep(300);
                    PassResult res = ApplyRules(false, true);
                    PrintPassResult("Restore", res);
                    return 0;
                }
                if (cmd == "--autostart")
                {
                    if (args.Length < 2)
                    {
                        Console.WriteLine("Usage: MiniTrayHide.exe --autostart on|off");
                        return 1;
                    }
                    string mode = args[1].Trim().ToLowerInvariant();
                    if (mode == "on")
                    {
                        SetAutostart(true);
                        return 0;
                    }
                    if (mode == "off")
                    {
                        SetAutostart(false);
                        return 0;
                    }
                    Console.WriteLine("Invalid value. Use 'on' or 'off'.");
                    return 1;
                }

                Console.WriteLine("Unknown argument: " + args[0]);
                PrintHelp();
                return 1;
            }

            RunBackgroundLoop();
            return 0;
        }

        private static void PrintHelp()
        {
            Console.WriteLine("MiniTrayHide - Lightweight Windows tray icon hider");
            Console.WriteLine("Usage:");
            Console.WriteLine("  MiniTrayHide.exe                 Run silently in background");
            Console.WriteLine("  MiniTrayHide.exe --once          Apply rules once and exit");
            Console.WriteLine("  MiniTrayHide.exe --list          List running processes in NotifyIconSettings");
            Console.WriteLine("  MiniTrayHide.exe --restore       Restore hidden icons and stop background instance");
            Console.WriteLine("  MiniTrayHide.exe --stop          Stop background instance");
            Console.WriteLine("  MiniTrayHide.exe --autostart on|off  Enable or disable startup with Windows");
        }

        private static void SetAutostart(bool enable)
        {
            using (RegistryKey key = Registry.CurrentUser.OpenSubKey(RunRegPath, true))
            {
                if (key == null)
                {
                    Console.WriteLine("Failed to open HKCU Run key.");
                    return;
                }

                if (enable)
                {
                    string exePath = Process.GetCurrentProcess().MainModule.FileName;
                    key.SetValue(RunValueName, "\"" + exePath + "\"", RegistryValueKind.String);
                    Console.WriteLine("Autostart enabled: " + exePath);
                }
                else
                {
                    if (key.GetValue(RunValueName) != null)
                    {
                        key.DeleteValue(RunValueName, false);
                    }
                    Console.WriteLine("Autostart disabled.");
                }
            }
        }

        private static void SignalEvent(string eventName, string label)
        {
            try
            {
                using (EventWaitHandle ev = EventWaitHandle.OpenExisting(eventName))
                {
                    ev.Set();
                    Console.WriteLine("Sent " + label + " signal to running MiniTrayHide.");
                }
            }
            catch (WaitHandleCannotBeOpenedException)
            {
                Console.WriteLine("No running MiniTrayHide instance found.");
            }
        }

        private static void RunBackgroundLoop()
        {
            bool createdNew;
            using (Mutex mutex = new Mutex(true, MutexName, out createdNew))
            {
                if (!createdNew)
                {
                    return;
                }

                using (EventWaitHandle stopEvent = new EventWaitHandle(false, EventResetMode.ManualReset, StopEventName))
                using (EventWaitHandle restoreEvent = new EventWaitHandle(false, EventResetMode.ManualReset, RestoreEventName))
                {
                    WaitHandle[] waits = new WaitHandle[] { stopEvent, restoreEvent };
                    List<Rule> cachedRules = null;
                    DateTime lastRulesMtime = DateTime.MinValue;
                    List<NotifyEntry> cachedEntries = null;
                    IntPtr lastTrayWnd = IntPtr.Zero;
                    int tick = 0;

                    while (true)
                    {
                        IntPtr trayWnd = FindWindowW("Shell_TrayWnd", null);
                        if (trayWnd != lastTrayWnd)
                        {
                            lastTrayWnd = trayWnd;
                            cachedEntries = null;
                        }

                        DateTime rulesMtime = File.Exists(RulesPath)
                            ? File.GetLastWriteTimeUtc(RulesPath)
                            : DateTime.MinValue;
                        if (cachedRules == null || rulesMtime != lastRulesMtime)
                        {
                            cachedRules = LoadRules();
                            lastRulesMtime = rulesMtime;
                            cachedEntries = null;
                        }

                        if (cachedEntries == null || (tick % 10) == 0)
                        {
                            cachedEntries = LoadNotifyEntries();
                        }

                        if (trayWnd != IntPtr.Zero && cachedRules.Count > 0)
                        {
                            ApplyRulesCore(cachedRules, cachedEntries, true, false);
                        }

                        if (tick == 0 || (tick % 10) == 0)
                        {
                            TrimMemory();
                        }
                        tick++;

                        int signaled = WaitHandle.WaitAny(waits, 3000);
                        if (signaled == 0)
                        {
                            break;
                        }
                        if (signaled == 1)
                        {
                            ApplyRules(false, false);
                            break;
                        }
                    }
                }
            }
        }

        private static void TrimMemory()
        {
            try
            {
                GC.Collect();
                GC.WaitForPendingFinalizers();
                SetProcessWorkingSetSize(Process.GetCurrentProcess().Handle, new IntPtr(-1), new IntPtr(-1));
            }
            catch
            {
            }
        }

        private static List<Rule> LoadRules()
        {
            List<Rule> rules = new List<Rule>();
            if (!File.Exists(RulesPath))
            {
                return rules;
            }

            string[] lines = File.ReadAllLines(RulesPath, Encoding.UTF8);
            for (int i = 0; i < lines.Length; i++)
            {
                string line = lines[i].Trim();
                if (line.Length == 0 || line.StartsWith("#") || line.StartsWith(";"))
                {
                    continue;
                }

                Rule rule = new Rule();
                rule.Raw = line;

                if (line.StartsWith("guid:", StringComparison.OrdinalIgnoreCase))
                {
                    string rest = line.Substring(5).Trim();
                    string guidPart = rest;
                    int pipeIdx = rest.IndexOf('|');
                    if (pipeIdx >= 0)
                    {
                        guidPart = rest.Substring(0, pipeIdx).Trim();
                        rule.TargetExe = rest.Substring(pipeIdx + 1).Trim();
                        rule.IsFullPath = rule.TargetExe.IndexOf('\\') >= 0 || rule.TargetExe.IndexOf('/') >= 0;
                    }

                    Guid g;
                    if (Guid.TryParse(guidPart, out g))
                    {
                        rule.IsGuidRule = true;
                        rule.TargetGuid = g;
                        rules.Add(rule);
                    }
                }
                else
                {
                    rule.IsGuidRule = false;
                    rule.TargetExe = line;
                    rule.IsFullPath = line.IndexOf('\\') >= 0 || line.IndexOf('/') >= 0;
                    rules.Add(rule);
                }
            }
            return rules;
        }

        private static List<NotifyEntry> LoadNotifyEntries()
        {
            List<NotifyEntry> entries = new List<NotifyEntry>();
            using (RegistryKey root = Registry.CurrentUser.OpenSubKey(NotifySettingsRegPath, false))
            {
                if (root == null)
                {
                    return entries;
                }

                string[] names = root.GetSubKeyNames();
                for (int i = 0; i < names.Length; i++)
                {
                    using (RegistryKey sub = root.OpenSubKey(names[i], false))
                    {
                        if (sub == null)
                        {
                            continue;
                        }

                        string execPath = sub.GetValue("ExecutablePath") as string;
                        if (string.IsNullOrEmpty(execPath))
                        {
                            continue;
                        }

                        NotifyEntry entry = new NotifyEntry();
                        entry.KeyName = names[i];
                        entry.ExecutablePath = execPath;
                        entry.FileName = Path.GetFileName(execPath);
                        entry.Tooltip = sub.GetValue("InitialTooltip") as string ?? "";

                        object uidObj = sub.GetValue("UID");
                        if (uidObj != null)
                        {
                            try
                            {
                                entry.Uid = Convert.ToUInt32(uidObj);
                                entry.HasUid = true;
                            }
                            catch
                            {
                            }
                        }

                        string guidStr = sub.GetValue("IconGuid") as string;
                        Guid g;
                        if (!string.IsNullOrEmpty(guidStr) && Guid.TryParse(guidStr, out g))
                        {
                            entry.IconGuid = g;
                            entry.HasGuid = true;
                        }

                        if (entry.HasUid || entry.HasGuid)
                        {
                            entries.Add(entry);
                        }
                    }
                }
            }
            return entries;
        }

        private static List<ProcInfo> GetRunningProcesses()
        {
            List<ProcInfo> list = new List<ProcInfo>();
            Process[] procs = Process.GetProcesses();
            StringBuilder sb = new StringBuilder(512);

            for (int i = 0; i < procs.Length; i++)
            {
                Process p = procs[i];
                try
                {
                    int pid = p.Id;
                    if (pid <= 4)
                    {
                        continue;
                    }

                    string fullPath = GetProcessPath(pid, sb);
                    if (string.IsNullOrEmpty(fullPath))
                    {
                        fullPath = p.ProcessName + ".exe";
                    }

                    ProcInfo info = new ProcInfo();
                    info.Pid = pid;
                    info.FullPath = fullPath;
                    info.FileName = Path.GetFileName(fullPath);
                    list.Add(info);
                }
                catch
                {
                }
                finally
                {
                    p.Dispose();
                }
            }
            return list;
        }

        private static string GetProcessPath(int pid, StringBuilder sb)
        {
            IntPtr hProc = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid);
            if (hProc == IntPtr.Zero)
            {
                return null;
            }
            try
            {
                sb.Length = 0;
                int size = sb.Capacity;
                if (QueryFullProcessImageNameW(hProc, 0, sb, ref size))
                {
                    return sb.ToString();
                }
                return null;
            }
            finally
            {
                CloseHandle(hProc);
            }
        }

        private static Dictionary<int, List<IntPtr>> CollectWindowsForPids(HashSet<int> targetPids)
        {
            Dictionary<int, List<IntPtr>> map = new Dictionary<int, List<IntPtr>>();
            if (targetPids.Count == 0)
            {
                return map;
            }

            EnumWindows(delegate(IntPtr hWnd, IntPtr lParam)
            {
                uint pid;
                GetWindowThreadProcessId(hWnd, out pid);
                int ipid = (int)pid;
                if (targetPids.Contains(ipid))
                {
                    AddWindow(map, ipid, hWnd);
                }
                return true;
            }, IntPtr.Zero);

            IntPtr child = IntPtr.Zero;
            while (true)
            {
                child = FindWindowExW(HWND_MESSAGE, child, null, null);
                if (child == IntPtr.Zero)
                {
                    break;
                }
                uint pid;
                GetWindowThreadProcessId(child, out pid);
                int ipid = (int)pid;
                if (targetPids.Contains(ipid))
                {
                    AddWindow(map, ipid, child);
                }
            }

            return map;
        }

        private static void AddWindow(Dictionary<int, List<IntPtr>> map, int pid, IntPtr hWnd)
        {
            List<IntPtr> list;
            if (!map.TryGetValue(pid, out list))
            {
                list = new List<IntPtr>();
                map[pid] = list;
            }
            list.Add(hWnd);
        }

        private static bool EntryMatchesProc(NotifyEntry entry, ProcInfo proc, bool requireFullPath)
        {
            if (requireFullPath)
            {
                return string.Equals(entry.ExecutablePath, proc.FullPath, StringComparison.OrdinalIgnoreCase);
            }
            if (entry.ExecutablePath.IndexOf('{') >= 0)
            {
                return string.Equals(entry.FileName, proc.FileName, StringComparison.OrdinalIgnoreCase);
            }
            return string.Equals(entry.ExecutablePath, proc.FullPath, StringComparison.OrdinalIgnoreCase)
                || string.Equals(entry.FileName, proc.FileName, StringComparison.OrdinalIgnoreCase);
        }

        private static bool ProcMatchesRule(ProcInfo proc, Rule rule)
        {
            if (string.IsNullOrEmpty(rule.TargetExe))
            {
                return false;
            }
            if (rule.IsFullPath)
            {
                return string.Equals(proc.FullPath, rule.TargetExe, StringComparison.OrdinalIgnoreCase);
            }
            return string.Equals(proc.FileName, rule.TargetExe, StringComparison.OrdinalIgnoreCase);
        }

        private static PassResult ApplyRules(bool hide, bool collectDetails)
        {
            List<Rule> rules = LoadRules();
            List<NotifyEntry> entries = LoadNotifyEntries();
            return ApplyRulesCore(rules, entries, hide, collectDetails);
        }

        private static PassResult ApplyRulesCore(List<Rule> rules, List<NotifyEntry> entries, bool hide, bool collectDetails)
        {
            PassResult result = new PassResult();
            if (rules.Count == 0)
            {
                return result;
            }

            List<ProcInfo> procs = GetRunningProcesses();
            HashSet<int> neededPids = new HashSet<int>();
            List<KeyValuePair<Rule, List<NotifyEntry>>> matchedRules = new List<KeyValuePair<Rule, List<NotifyEntry>>>();

            for (int r = 0; r < rules.Count; r++)
            {
                Rule rule = rules[r];
                List<NotifyEntry> ruleEntries = new List<NotifyEntry>();

                if (rule.IsGuidRule)
                {
                    for (int e = 0; e < entries.Count; e++)
                    {
                        if (entries[e].HasGuid && entries[e].IconGuid == rule.TargetGuid)
                        {
                            ruleEntries.Add(entries[e]);
                        }
                    }

                    if (ruleEntries.Count == 0)
                    {
                        NotifyEntry synthetic = new NotifyEntry();
                        synthetic.HasGuid = true;
                        synthetic.IconGuid = rule.TargetGuid;
                        synthetic.FileName = rule.TargetExe ?? "";
                        synthetic.ExecutablePath = rule.TargetExe ?? "";
                        ruleEntries.Add(synthetic);
                    }

                    for (int e = 0; e < ruleEntries.Count; e++)
                    {
                        NotifyEntry entry = ruleEntries[e];
                        for (int p = 0; p < procs.Count; p++)
                        {
                            if (!string.IsNullOrEmpty(rule.TargetExe))
                            {
                                if (ProcMatchesRule(procs[p], rule))
                                {
                                    neededPids.Add(procs[p].Pid);
                                }
                            }
                            else if (!string.IsNullOrEmpty(entry.FileName) &&
                                     string.Equals(entry.FileName, procs[p].FileName, StringComparison.OrdinalIgnoreCase))
                            {
                                neededPids.Add(procs[p].Pid);
                            }
                        }
                    }
                }
                else
                {
                    List<ProcInfo> matchingProcs = new List<ProcInfo>();
                    for (int p = 0; p < procs.Count; p++)
                    {
                        if (ProcMatchesRule(procs[p], rule))
                        {
                            matchingProcs.Add(procs[p]);
                            neededPids.Add(procs[p].Pid);
                        }
                    }

                    if (matchingProcs.Count > 0)
                    {
                        for (int e = 0; e < entries.Count; e++)
                        {
                            NotifyEntry entry = entries[e];
                            for (int p = 0; p < matchingProcs.Count; p++)
                            {
                                if (EntryMatchesProc(entry, matchingProcs[p], rule.IsFullPath))
                                {
                                    ruleEntries.Add(entry);
                                    break;
                                }
                            }
                        }
                    }
                }

                if (ruleEntries.Count > 0)
                {
                    matchedRules.Add(new KeyValuePair<Rule, List<NotifyEntry>>(rule, ruleEntries));
                }
            }

            Dictionary<int, List<IntPtr>> pidWindows = CollectWindowsForPids(neededPids);

            for (int r = 0; r < matchedRules.Count; r++)
            {
                Rule rule = matchedRules[r].Key;
                List<NotifyEntry> ruleEntries = matchedRules[r].Value;

                for (int e = 0; e < ruleEntries.Count; e++)
                {
                    NotifyEntry entry = ruleEntries[e];
                    result.MatchedEntries++;
                    bool anyOk = false;

                    if (entry.HasGuid)
                    {
                        if (SetGuidIconHidden(IntPtr.Zero, entry.IconGuid, hide))
                        {
                            anyOk = true;
                            result.SucceededCalls++;
                        }
                    }

                    for (int p = 0; p < procs.Count; p++)
                    {
                        ProcInfo proc = procs[p];
                        bool procMatch = rule.IsGuidRule
                            ? (!string.IsNullOrEmpty(rule.TargetExe)
                                ? ProcMatchesRule(proc, rule)
                                : (!string.IsNullOrEmpty(entry.FileName) && string.Equals(entry.FileName, proc.FileName, StringComparison.OrdinalIgnoreCase)))
                            : (ProcMatchesRule(proc, rule) && EntryMatchesProc(entry, proc, rule.IsFullPath));

                        if (!procMatch)
                        {
                            continue;
                        }

                        List<IntPtr> windows;
                        if (!pidWindows.TryGetValue(proc.Pid, out windows))
                        {
                            continue;
                        }

                        for (int w = 0; w < windows.Count; w++)
                        {
                            IntPtr hWnd = windows[w];
                            if (entry.HasGuid && !anyOk)
                            {
                                if (SetGuidIconHidden(hWnd, entry.IconGuid, hide))
                                {
                                    anyOk = true;
                                    result.SucceededCalls++;
                                }
                            }
                            if (entry.HasUid)
                            {
                                if (SetUidIconHidden(hWnd, entry.Uid, hide))
                                {
                                    anyOk = true;
                                    result.SucceededCalls++;
                                }
                            }
                        }
                    }

                    if (collectDetails)
                    {
                        string idStr = entry.HasGuid
                            ? "GUID=" + entry.IconGuid.ToString("B")
                            : "UID=" + entry.Uid;
                        result.Details.Add(string.Format(
                            "[{0}] {1} ({2}) -> {3}",
                            anyOk ? "OK" : "SKIP",
                            string.IsNullOrEmpty(entry.FileName) ? rule.Raw : entry.FileName,
                            idStr,
                            anyOk ? (hide ? "hidden" : "restored") : "no matching window/icon"));
                    }
                }
            }

            return result;
        }

        private static bool SetUidIconHidden(IntPtr hWnd, uint uId, bool hide)
        {
            NOTIFYICONDATAW nid = new NOTIFYICONDATAW();
            nid.cbSize = (uint)Marshal.SizeOf(typeof(NOTIFYICONDATAW));
            nid.hWnd = hWnd;
            nid.uID = uId;
            nid.uFlags = NIF_STATE;
            nid.dwState = hide ? NIS_HIDDEN : 0;
            nid.dwStateMask = NIS_HIDDEN;
            return Shell_NotifyIconW(NIM_MODIFY, ref nid);
        }

        private static bool SetGuidIconHidden(IntPtr hWnd, Guid guid, bool hide)
        {
            NOTIFYICONDATAW nid = new NOTIFYICONDATAW();
            nid.cbSize = (uint)Marshal.SizeOf(typeof(NOTIFYICONDATAW));
            nid.hWnd = hWnd;
            nid.uFlags = NIF_GUID | NIF_STATE;
            nid.dwState = hide ? NIS_HIDDEN : 0;
            nid.dwStateMask = NIS_HIDDEN;
            nid.guidItem = guid;
            return Shell_NotifyIconW(NIM_MODIFY, ref nid);
        }

        private static void ListRunningTrayIcons()
        {
            List<NotifyEntry> entries = LoadNotifyEntries();
            List<ProcInfo> procs = GetRunningProcesses();
            HashSet<string> printed = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

            Console.WriteLine("Running processes with NotifyIconSettings entries:");
            for (int e = 0; e < entries.Count; e++)
            {
                NotifyEntry entry = entries[e];
                for (int p = 0; p < procs.Count; p++)
                {
                    if (EntryMatchesProc(entry, procs[p], false))
                    {
                        string idStr = entry.HasGuid
                            ? "guid:" + entry.IconGuid.ToString("B")
                            : "UID=" + entry.Uid;
                        string line = string.Format("  {0} | {1} | Path={2} | Tip={3}",
                            procs[p].FileName, idStr, entry.ExecutablePath, entry.Tooltip);
                        if (printed.Add(line))
                        {
                            Console.WriteLine(line);
                        }
                    }
                }
            }
        }

        private static void PrintPassResult(string action, PassResult res)
        {
            Console.WriteLine(string.Format("{0}: matched={1}, succeeded={2}", action, res.MatchedEntries, res.SucceededCalls));
            for (int i = 0; i < res.Details.Count; i++)
            {
                Console.WriteLine("  " + res.Details[i]);
            }
        }
    }
}
