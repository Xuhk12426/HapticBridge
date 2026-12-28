using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text.Json;

namespace HapticBridge.Core.Spatial;

public static class Files
{
    public static void Save<T>(string path, T value)
    {
        EnsureDirectory(Path.GetDirectoryName(Path.GetFullPath(path))!);
        var destination=new FileInfo(path);
        if(destination.LinkTarget!=null || (destination.Exists&&(destination.Attributes&FileAttributes.ReparsePoint)!=0))
            throw new IOException("Linked workspace destination.");
        string temp = path + "." + Guid.NewGuid().ToString("N") + ".pending";
        bool ownsTemp=false;
        try
        {
            using (var f = new FileStream(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                ownsTemp=true;
                JsonSerializer.Serialize(f, value, SpatialProfile.Options);
                f.Flush(true);
            }
            File.Move(temp, path, true);
        }
        finally { if(ownsTemp)File.Delete(temp); }
    }
    public static T? Load<T>(string path)
    {
        if (!File.Exists(path)) return default;
        return JsonSerializer.Deserialize<T>(ReadBounded(path,1048576), SpatialProfile.Options);
    }
    public static byte[] ReadBounded(string path, int maximum)
    {
        PlainDirectory(Path.GetDirectoryName(Path.GetFullPath(path))!);
        var info=new FileInfo(path);
        if (maximum<1 || info.LinkTarget!=null || (info.Attributes & FileAttributes.ReparsePoint)!=0 ||
            info.Length>maximum) throw new InvalidDataException("Invalid or oversized workspace file.");
        using var stream=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read);
        if(stream.Length>maximum)throw new InvalidDataException("Oversized workspace file.");
        var data=new byte[checked((int)stream.Length)];
        stream.ReadExactly(data);
        if(stream.ReadByte()!=-1)throw new InvalidDataException("Workspace file changed while reading.");
        return data;
    }
    public static string EnsureDirectory(string path)
    {
        var target=new DirectoryInfo(path);
        for(var parent=target;parent!=null;parent=parent.Parent)
            if(parent.Exists&&(parent.Attributes&FileAttributes.ReparsePoint)!=0)
                throw new IOException("Linked workspace parent.");
        Directory.CreateDirectory(target.FullName);
        return PlainDirectory(target.FullName);
    }
    public static string PlainDirectory(string path)
    {
        var root = new DirectoryInfo(path);
        for (var p = root; p != null; p = p.Parent)
            if (!p.Exists || p.Attributes.HasFlag(FileAttributes.ReparsePoint)) throw new IOException("Missing or linked game folder");
        return root.FullName;
    }
}

public sealed class Catalog(string root)
{
    private string ManualPath => Path.Combine(root, "library.paths");
    public IEnumerable<Game> Manual()
    {
        foreach (string path in Files.Load<string[]>(ManualPath) ?? [])
        {
            Game game;
            try { game = Game.Manual(path); } catch (Exception e) when (e is IOException or InvalidDataException or UnauthorizedAccessException) { continue; }
            yield return game;
        }
    }
    public void Change(Game game, bool remove)
    {
        if (!game.Id.StartsWith("local-") || game.Launch == null) throw new InvalidOperationException("Select a manual entry.");
        var paths = (Files.Load<string[]>(ManualPath) ?? []).ToHashSet(StringComparer.OrdinalIgnoreCase);
        if (remove) paths.Remove(game.Launch);
        else paths.Add(game.Launch);
        Files.Save(ManualPath, paths.ToArray());
    }
    // Deduplicate only proven identities and exactly matching launch/executable
    // paths. Callers put explicitly registered manual entries first so their
    // settings are not hidden by an automatically discovered duplicate.
    public static IEnumerable<Game> Deduplicate(IEnumerable<Game> games)
    {
        var ids = new HashSet<string>(StringComparer.Ordinal);
        var launches = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var executables = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var game in games)
        {
            if (ids.Contains(game.Id) || (game.Launch != null && launches.Contains(game.Launch)) ||
                (game.ExecutablePath != null && executables.Contains(game.ExecutablePath))) continue;
            ids.Add(game.Id);
            if (game.Launch != null) launches.Add(game.Launch);
            if (game.ExecutablePath != null) executables.Add(game.ExecutablePath);
            yield return game;
        }
    }

    public static IEnumerable<Game> Epic(string manifests)
    {
        if (!Directory.Exists(manifests)) yield break;
        foreach (string path in Directory.EnumerateFiles(manifests, "*.item").Take(2000))
        {
            Game game;
            try
            {
                var data = Files.Load<JsonElement>(path);
                string Get(string name) => data.GetProperty(name).GetString()!;
                string app = Get("AppName");
                if (!ProgramGraph.ValidId(app)) continue;
                string folder = Files.PlainDirectory(Get("InstallLocation"));
                string exe = Path.GetFullPath(Get("LaunchExecutable"), folder);
                if (!exe.StartsWith(folder + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase) || !File.Exists(exe)) continue;
                game = new("epic-" + Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(System.Text.Encoding.UTF8.GetBytes(app))),
                    Get("DisplayName"), "com.epicgames.launcher://apps/" + app + "?action=launch&silent=true",
                    GameBuildStamp.For(Get("AppVersionString"), folder))
                { Folder = folder, ExecutablePath = exe, Manifest = path, SourceBuild = Get("AppVersionString") };
            }
            catch (Exception e) when (e is IOException or InvalidDataException or JsonException or InvalidOperationException or KeyNotFoundException or ArgumentException or UnauthorizedAccessException) { continue; }
            yield return game;
        }
    }
}

public sealed class PlayGate : IDisposable
{
    private readonly object sync = new();
    private CancellationTokenSource? job;
    private Task running = Task.CompletedTask;
    private long blockedUntil;
    private bool busy = true, closed;
    public bool Profiling { get { lock (sync) return !running.IsCompleted; } }
    public bool Busy { get { lock (sync) return busy || Environment.TickCount64 < blockedUntil; } }
    public void Observe(bool playing)
    {
        lock (sync)
        {
            if (playing) { blockedUntil = Math.Max(blockedUntil, Environment.TickCount64 + 3000); job?.Cancel(); }
            busy = playing;
        }
    }
    public Task Profile(Func<CancellationToken, Task> action)
    {
        lock (sync)
        {
            if (closed || Busy || !running.IsCompleted) throw new InvalidOperationException("Finish gameplay, remote sessions and other jobs first.");
            job?.Dispose();
            job = new();
            var token = job.Token;
            return running = Task.Run(() => action(token), token);
        }
    }
    public void Cancel() { lock (sync) job?.Cancel(); }
    public async Task Barrier()
    {
        Task wait;
        lock (sync) { blockedUntil = Environment.TickCount64 + 30000; job?.Cancel(); wait = running; }
        // A failed job has already reported its error to the UI. Only a live worker can block launch.
        try { await wait; } catch (Exception) when (!LocalWorker.Alive) { }
        if (LocalWorker.Alive) throw new InvalidOperationException("Inference worker still running.");
    }
    public void Dispose() { lock (sync) { closed = true; job?.Cancel(); } }
}

public sealed class ProcessWatch
{
    public int? SelectedPid { get; private set; }
    public int ActiveGameCount { get; private set; }
    private Dictionary<int, (Game Game, long Start)> tracked = new();
    public Game? Scan(IEnumerable<Game> games)
    {
        var list = games.Where(g => g.Folder != null || g.AmbiguousFolders is {Length:>0}).ToArray();
        if (list.Length == 0) { tracked.Clear(); SelectedPid = null; ActiveGameCount = 0; return null; }
        var running = new Dictionary<int, (Game Game, long Start)>();
        var parents = OperatingSystem.IsWindows() ? Parents() : new Dictionary<int, int>();
        var candidates = new Dictionary<int, long>();
        var ambiguous = new HashSet<string>(StringComparer.Ordinal);
        foreach (var p in Process.GetProcesses())
            using (p)
            {
                if (p.Id == Environment.ProcessId) continue;
                try
                {
                    if (p.MainModule?.FileName is not string path) continue;
                    long start = p.StartTime.Ticks;
                    candidates[p.Id] = start;
                    Game? match=null;
                    int best=0;
                    List<string>? tied=null;
                    foreach(var g in list)
                    {
                        if(g.AmbiguousFolders is {Length:>0} folders)
                        {
                            if(folders.Any(folder=>path.StartsWith(folder+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase)))
                                ambiguous.Add(g.Id);
                            continue;
                        }
                        bool manual=g.Id.StartsWith("local-");
                        int score=string.Equals(path,g.ExecutablePath ?? (manual?g.Launch:null),StringComparison.OrdinalIgnoreCase)
                            ? int.MaxValue : !manual && path.StartsWith(g.Folder+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase)
                            ? g.Folder!.Length : 0;
                        if(score==0 || score<best)continue;
                        if(score>best){match=g;best=score;tied=null;continue;}
                        if(match!.Id!=g.Id) {tied??=[match.Id]; if(!tied.Contains(g.Id))tied.Add(g.Id);}
                    }
                    if(tied!=null)ambiguous.UnionWith(tied);
                    else if(match!=null)running[p.Id]=(match,start);
                    else if(tracked.TryGetValue(p.Id,out var old)&&old.Start==start &&
                        list.Any(g=>g.Id==old.Game.Id && g.Build==old.Game.Build))
                        running[p.Id]=old;
                }
                catch (Exception e) when (e is InvalidOperationException or System.ComponentModel.Win32Exception or NotSupportedException or IOException) { }
            }
        for (int depth = 0; depth < 6; depth++)
            foreach (var (id, start) in candidates)
                if (parents.TryGetValue(id, out int parent) && running.TryGetValue(parent, out var owner) && owner.Start <= start)
                    running.TryAdd(id, (owner.Game, start));
        tracked = running;
        ActiveGameCount = running.Values.Select(x => x.Game.Id).Concat(ambiguous).Distinct(StringComparer.Ordinal).Count();
        // Avoid assigning another game's PCM/observations to an arbitrary
        // first match. Both still count as active for profiler exclusion.
        if (ActiveGameCount != 1 || ambiguous.Count>0 || running.Count==0) { SelectedPid = null; return null; }
        var first = running.OrderBy(x => x.Value.Start).ThenBy(x => x.Key).First();
        SelectedPid = first.Key;
        return first.Value.Game;
    }
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct Entry
    {
        public uint Size, Usage, Id; public nuint Heap; public uint Module, Threads, Parent, Priority, Flags;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)] public string Name;
    }
    [DllImport("kernel32")] private static extern nint CreateToolhelp32Snapshot(uint flags, uint process);
    [DllImport("kernel32")] private static extern bool Process32FirstW(nint handle, ref Entry entry);
    [DllImport("kernel32")] private static extern bool Process32NextW(nint handle, ref Entry entry);
    [DllImport("kernel32")] private static extern bool CloseHandle(nint handle);
    private static Dictionary<int, int> Parents()
    {
        var result = new Dictionary<int, int>();
        var snapshot = CreateToolhelp32Snapshot(2, 0);
        if (snapshot == -1) throw new IOException("Process inventory unavailable");
        try
        {
            var item = new Entry { Size = (uint)Marshal.SizeOf<Entry>() };
            if (!Process32FirstW(snapshot, ref item)) throw new IOException("Cannot read processes");
            do { result[(int)item.Id] = (int)item.Parent; } while (Process32NextW(snapshot, ref item));
        }
        finally { CloseHandle(snapshot); }
        return result;
    }
}
