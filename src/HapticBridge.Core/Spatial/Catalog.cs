using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Text;
using Microsoft.Win32.SafeHandles;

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
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
    private static extern uint GetFinalPathNameByHandle(SafeFileHandle file,StringBuilder path,uint capacity,uint flags);
    [StructLayout(LayoutKind.Sequential)]
    private struct NativeFileId {public ulong Volume;public Guid Id;}
    [StructLayout(LayoutKind.Sequential)]
    private struct LegacyFileId
    {
        public uint Attributes,CreationLow,CreationHigh,AccessLow,AccessHigh,WriteLow,WriteHigh,Volume,
            SizeHigh,SizeLow,Links,IndexHigh,IndexLow;
    }
    [DllImport("kernel32.dll",SetLastError=true)]
    [return:MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetFileInformationByHandle(SafeFileHandle file,out LegacyFileId info);
    [DllImport("kernel32.dll",SetLastError=true)]
    [return:MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetFileInformationByHandleEx(SafeFileHandle file,int infoClass,out NativeFileId info,uint size);

    // Verify the opened handle, not just the directory entry. This rejects a
    // symlink/reparse substituted between the preflight and the open.
    public static FileStream OpenScopedRead(string root,string path,FileShare sharing=FileShare.Read,int bufferSize=4096)
    {
        string scope=PlainDirectory(root),full=Path.GetFullPath(path);
        var comparison=OperatingSystem.IsWindows()?StringComparison.OrdinalIgnoreCase:StringComparison.Ordinal;
        string prefix=Path.EndsInDirectorySeparator(scope)?scope:scope+Path.DirectorySeparatorChar;
        if(!full.StartsWith(prefix,comparison))throw new InvalidDataException("File is outside the authorized directory.");
        PlainDirectory(Path.GetDirectoryName(full)!);
        var info=new FileInfo(full);
        if(info.LinkTarget!=null)throw new InvalidDataException("Linked files are not supported.");
        if(!info.Exists)throw new FileNotFoundException("Scoped file is unavailable.",full);
        if((info.Attributes&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException("Linked files are not supported.");
        var stream=new FileStream(full,FileMode.Open,FileAccess.Read,sharing,bufferSize);
        try { VerifyOpenedPath(stream,full); return stream; }
        catch{stream.Dispose();throw;}
    }

    internal static void VerifyOpenedPath(FileStream stream,string full)
    {
        string? actual;
        var comparison=OperatingSystem.IsWindows()?StringComparison.OrdinalIgnoreCase:StringComparison.Ordinal;
        if(OperatingSystem.IsWindows())
        {
            var buffer=new StringBuilder(1024);
            uint n=GetFinalPathNameByHandle(stream.SafeFileHandle,buffer,(uint)buffer.Capacity,0);
            if(n>=buffer.Capacity&&n<32768)
            {buffer.EnsureCapacity((int)n+1);n=GetFinalPathNameByHandle(stream.SafeFileHandle,buffer,(uint)buffer.Capacity,0);}
            if(n==0||n>=buffer.Capacity)throw new IOException("Cannot verify opened file path.");
            actual=buffer.ToString();
            if(actual.StartsWith(@"\\?\UNC\",StringComparison.OrdinalIgnoreCase))actual=@"\\"+actual[8..];
            else if(actual.StartsWith(@"\\?\",StringComparison.Ordinal))actual=actual[4..];
        }
        else if(OperatingSystem.IsLinux())
            actual=new FileInfo("/proc/self/fd/"+stream.SafeFileHandle.DangerousGetHandle().ToInt64()).LinkTarget;
        else throw new PlatformNotSupportedException("Scoped file verification requires Windows or Linux.");
        if(actual==null || !string.Equals(Path.GetFullPath(actual),full,comparison))
            throw new IOException("Opened file path changed or does not match the authorized path.");
    }

    // A durable empty lease file: an open exclusive handle, not the existence
    // of the file, indicates ownership. Never truncate or remove it. A
    // cooperating crashed process releases the handle automatically.
    internal static FileStream ExclusiveLease(string directory,string leaf)
    {
        string root=PlainDirectory(directory);
        if(Path.GetFileName(leaf)!=leaf)throw new InvalidDataException("Invalid lease name.");
        string full=Path.Combine(root,leaf);
        var info=new FileInfo(full);
        if(info.LinkTarget!=null || info.Exists&&info.Attributes.HasFlag(FileAttributes.ReparsePoint))
            throw new IOException("Linked lease files are unsupported.");
        if(info.Exists)return OpenScopedRead(root,full,FileShare.None);
        FileStream? created=null;
        try
        {
            try{created=new FileStream(full,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None);}
            catch(IOException) when(File.Exists(full)){return OpenScopedRead(root,full,FileShare.None);}
            VerifyOpenedPath(created,full);
            return created;
        }
        catch{created?.Dispose();throw;}
    }

    // Identity follows the actual opened inode/file ID, not delayed watcher
    // notifications, creation timestamps or a potentially detached pathname.
    internal static string FileIdentity(FileStream stream)
    {
        if(OperatingSystem.IsWindows())
        {
            if(GetFileInformationByHandleEx(stream.SafeFileHandle,18,out var info,(uint)Marshal.SizeOf<NativeFileId>()))
                return info.Volume.ToString("X")+":"+info.Id.ToString("N");
            if(GetFileInformationByHandle(stream.SafeFileHandle,out var legacy))
                return legacy.Volume.ToString("X")+":"+legacy.IndexHigh.ToString("X8")+legacy.IndexLow.ToString("X8");
            throw new IOException("Cannot verify event-log file identity.");
        }
        if(OperatingSystem.IsLinux())
        {
            string? mount=null,inode=null;
            foreach(string line in File.ReadLines("/proc/self/fdinfo/"+stream.SafeFileHandle.DangerousGetHandle().ToInt64()))
            {
                if(line.StartsWith("mnt_id:",StringComparison.Ordinal))mount=line[7..].Trim();
                if(line.StartsWith("ino:",StringComparison.Ordinal))inode=line[4..].Trim();
            }
            if(mount!=null&&inode!=null)return mount+":"+inode;
        }
        throw new IOException("Cannot verify event-log file identity.");
    }

    public static byte[] ReadBounded(string path, int maximum)
    {
        PlainDirectory(Path.GetDirectoryName(Path.GetFullPath(path))!);
        var info=new FileInfo(path);
        if (maximum<1 || info.LinkTarget!=null || (info.Attributes & FileAttributes.ReparsePoint)!=0 ||
            info.Length>maximum) throw new InvalidDataException("Invalid or oversized workspace file.");
        using var stream=OpenScopedRead(Path.GetDirectoryName(Path.GetFullPath(path))!,path);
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
            try { game = Game.Manual(path); }
            catch (Exception e) when (e is IOException or InvalidDataException or UnauthorizedAccessException or ArgumentException)
            {
                try{game=Game.UnavailableManual(path);}
                catch(Exception invalid) when(invalid is ArgumentException or InvalidDataException){continue;}
            }
            yield return game;
        }
    }
    public void Change(Game game, bool remove)
    {
        if (!game.Id.StartsWith("local-",StringComparison.Ordinal) || game.Launch == null) throw new InvalidOperationException("Select a manual entry.");
        if(!remove)game.RequireCurrentBuild();
        using var lease=Files.ExclusiveLease(Files.EnsureDirectory(root),".catalog.lock");
        var paths = (Files.Load<string[]>(ManualPath) ?? []).ToHashSet(StringComparer.OrdinalIgnoreCase);
        if (remove) paths.Remove(game.Launch);
        else paths.Add(game.Launch);
        Files.Save(ManualPath, paths.ToArray());
    }
    public void Relocate(Game unavailable,Game replacement)
    {
        if(!unavailable.Id.StartsWith("local-",StringComparison.Ordinal)||unavailable.Build!=""||unavailable.Launch==null||
            !replacement.Id.StartsWith("local-",StringComparison.Ordinal)||replacement.Launch==null)
            throw new InvalidOperationException("Select an unavailable manual entry and a valid replacement executable.");
        replacement.RequireCurrentBuild();
        using var lease=Files.ExclusiveLease(Files.EnsureDirectory(root),".catalog.lock");
        var paths=(Files.Load<string[]>(ManualPath)??[]).ToHashSet(StringComparer.OrdinalIgnoreCase);
        if(!paths.Remove(unavailable.Launch))throw new IOException("Original manual entry is no longer registered.");
        paths.Add(replacement.Launch);
        Files.Save(ManualPath,paths.ToArray());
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

    internal static string SafeTitle(string? value,string fallback)
    {
        string clean=new string((value??"").Where(c=>!char.IsControl(c)).Take(128).ToArray()).Trim();
        return clean.Length==0?fallback:clean;
    }
    public static IEnumerable<Game> Epic(string manifests)
    {
        if (!Directory.Exists(manifests)) yield break;
        var discovered=new Dictionary<string,Game>(StringComparer.Ordinal);
        foreach (string path in Directory.EnumerateFiles(manifests, "*.item").Take(2000))
        {
            Game game;
            try
            {
                var data = Files.Load<JsonElement>(path);
                string Get(string name) => data.GetProperty(name).GetString()!;
                string app = Get("AppName"),version=Get("AppVersionString");
                if (!ProgramGraph.ValidId(app)||string.IsNullOrWhiteSpace(version)||version.Length>256) continue;
                string folder = Files.PlainDirectory(Get("InstallLocation"));
                string exe = Path.GetFullPath(Get("LaunchExecutable"), folder);
                if (!exe.StartsWith(folder + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase) ||
                    !Path.GetExtension(exe).Equals(".exe",StringComparison.OrdinalIgnoreCase)||!File.Exists(exe)) continue;
                using(var verified=Files.OpenScopedRead(folder,exe,FileShare.ReadWrite|FileShare.Delete)){}
                game = new("epic-" + Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(System.Text.Encoding.UTF8.GetBytes(app))),
                    SafeTitle(Get("DisplayName"),app), "com.epicgames.launcher://apps/" + app + "?action=launch&silent=true",
                    GameBuildStamp.For(version, folder, exe))
                { Folder = folder, ExecutablePath = exe, Manifest = path, SourceBuild = version };
            }
            catch (Exception e) when (e is IOException or InvalidDataException or JsonException or InvalidOperationException or KeyNotFoundException or ArgumentException or UnauthorizedAccessException) { continue; }
            if(!discovered.TryGetValue(game.Id,out var old))discovered[game.Id]=game;
            else if(old.AmbiguousFolders is {Length:>0} existing)
                discovered[game.Id]=old with {AmbiguousFolders=[..existing.Append(game.Folder!).Distinct(StringComparer.OrdinalIgnoreCase)]};
            else if(!string.Equals(old.Folder,game.Folder,StringComparison.OrdinalIgnoreCase)||
                !string.Equals(old.ExecutablePath,game.ExecutablePath,StringComparison.OrdinalIgnoreCase)||old.Build!=game.Build)
                discovered[game.Id]=old with {Folder=null,ExecutablePath=null,Build="",AmbiguousFolders=[..new[]{old.Folder!,game.Folder!}.Distinct(StringComparer.OrdinalIgnoreCase)]};
        }
        foreach(var game in discovered.Values)yield return game;
    }
}

public sealed class ProfilingInProgressException : InvalidOperationException
{
    public const string WaitMessage = "Adaptive profiling is running on the PC. Please wait for it to finish.";
    public ProfilingInProgressException() : base(WaitMessage) { }
}

public sealed class MaintenanceInProgressException : InvalidOperationException
{
    public const string WaitMessage = "Game adapter maintenance is in progress on the PC. Please wait for it to finish.";
    public MaintenanceInProgressException() : base(WaitMessage) { }
}

public sealed class PlayGate : IDisposable
{
    private readonly object sync = new();
    private CancellationTokenSource? job;
    private Task running = Task.CompletedTask;
    private TaskCompletionSource? maintenance;
    private long blockedUntil;
    private bool busy = true, closed;
    public bool Profiling { get { lock (sync) return !running.IsCompleted || LocalWorker.Alive; } }
    public bool Maintenance { get { lock(sync) return maintenance!=null; } }
    public bool Busy { get { lock (sync) return busy || maintenance!=null || Environment.TickCount64 < blockedUntil; } }

    // Directory mutations must be mutually exclusive with an app-managed
    // launch reservation and with profiling, but are not AI jobs. Do not
    // cancel an installer midway through its durable/reversible operation.
    public IDisposable BeginMaintenance()
    {
        lock(sync)
        {
            if(closed)throw new ObjectDisposedException(nameof(PlayGate));
            if(maintenance!=null)throw new MaintenanceInProgressException();
            if(Busy||Profiling)throw new InvalidOperationException("Finish gameplay, remote sessions and other jobs first.");
            maintenance=new(TaskCreationOptions.RunContinuationsAsynchronously);
            return new MaintenanceLease(this,maintenance);
        }
    }
    private sealed class MaintenanceLease(PlayGate owner,TaskCompletionSource completion) : IDisposable
    {
        private int released;
        public void Dispose()
        {
            if(Interlocked.Exchange(ref released,1)!=0)return;
            lock(owner.sync)
            {
                if(!ReferenceEquals(owner.maintenance,completion))return;
                owner.maintenance=null;
                completion.TrySetResult();
            }
        }
    }
    private Task Quiescence()
        => maintenance is {} active ? Task.WhenAll(running,active.Task) : running;
    public void Observe(bool playing)
    {
        lock (sync)
        {
            if (playing) { blockedUntil = Math.Max(blockedUntil, Environment.TickCount64 + 3000); job?.Cancel(); }
            busy = playing;
        }
    }
    // External launches cannot be prevented by the library. Once observed,
    // cancel setup and do not activate the new game output until the worker
    // has actually unloaded. The wait is outside the shared launch/job lock.
    public async Task ObserveAndQuiesce()
    {
        Task wait;
        lock (sync)
        {
            if(closed)throw new ObjectDisposedException(nameof(PlayGate));
            Observe(true);
            wait=Quiescence();
        }
        try { await wait.ConfigureAwait(false); }
        catch(Exception) when(!LocalWorker.Alive) { }
        if(LocalWorker.Alive)throw new InvalidOperationException("Inference worker still running.");
    }
    public Task Profile(Func<CancellationToken, Task> action)
    {
        lock (sync)
        {
            if(maintenance!=null)throw new MaintenanceInProgressException();
            if (closed || Busy || Profiling) throw new InvalidOperationException("Finish gameplay, remote sessions and other jobs first.");
            job?.Dispose();
            job = new();
            var token = job.Token;
            return running = Task.Run(() => action(token), token);
        }
    }
    // User-initiated launches must not silently cancel a profile. Reserve
    // the foreground session under the same lock used to start profiling.
    public Task RequireLaunchReady()
    {
        lock (sync)
        {
            if (closed) throw new ObjectDisposedException(nameof(PlayGate));
            if(maintenance!=null)throw new MaintenanceInProgressException();
            if (Profiling) throw new ProfilingInProgressException();
            blockedUntil = Math.Max(blockedUntil, Environment.TickCount64 + 30000);
            return Task.CompletedTask;
        }
    }
    public void Cancel() { lock (sync) job?.Cancel(); }
    public async Task Barrier()
    {
        Task wait;
        lock (sync) { blockedUntil = Environment.TickCount64 + 30000; job?.Cancel(); wait = Quiescence(); }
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
    public bool AmbiguousSession { get; private set; }
    private Dictionary<int, (Game Game, long Start)> tracked = new();
    public Game? Scan(IEnumerable<Game> games)
    {
        var list = games.Where(g => g.Folder != null || g.AmbiguousFolders is {Length:>0}).ToArray();
        AmbiguousSession=false;
        if (list.Length == 0) { tracked.Clear(); SelectedPid = null; ActiveGameCount = 0; return null; }
        var running = new Dictionary<int, (Game Game, long Start)>();
        var parents = OperatingSystem.IsWindows() ? Parents() : new Dictionary<int, int>();
        var candidates = new Dictionary<int, long>();
        var ambiguous = new HashSet<string>(StringComparer.Ordinal);
        var unresolvedProcesses=new Dictionary<int,List<string>>();
        foreach (var p in Process.GetProcesses())
            using (p)
            {
                if (p.Id == Environment.ProcessId) continue;
                try
                {
                    long start = p.StartTime.Ticks;
                    candidates[p.Id] = start;
                    if(OperatingSystem.IsLinux()&&LinuxParent(p.Id) is int parentId)parents[p.Id]=parentId;
                    string? path;
                    try{path=p.MainModule?.FileName;}
                    catch(Exception e) when(e is InvalidOperationException or System.ComponentModel.Win32Exception or NotSupportedException or IOException){path=null;}
                    if(path==null)
                    {
                        // Only reuse a previously proven pid/start identity,
                        // never infer a new game from an inaccessible process.
                        if(tracked.TryGetValue(p.Id,out var known)&&known.Start==start&&list.Any(g=>g.Id==known.Game.Id&&g.Build==known.Game.Build))
                            running[p.Id]=known;
                        continue;
                    }
                    Game? match=null;
                    int best=0;
                    List<string>? tied=null, unresolved=null;
                    foreach(var g in list)
                    {
                        if(g.AmbiguousFolders is {Length:>0} folders)
                        {
                            if(folders.Any(folder=>path.StartsWith(folder+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase)))
                                (unresolved??=[]).Add(g.Id);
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
                    // Explicitly registering the exact executable resolves an
                    // ambiguous store folder for this process. Other running
                    // ambiguous installs still prevent attribution.
                    bool explicitManual=match!=null&&tied==null&&best==int.MaxValue&&match.Id.StartsWith("local-",StringComparison.Ordinal);
                    if(unresolved!=null&&!explicitManual)unresolvedProcesses[p.Id]=unresolved;
                    if(tied!=null)ambiguous.UnionWith(tied);
                    else if(match!=null)running[p.Id]=(match,start);
                    else if(tracked.TryGetValue(p.Id,out var old)&&old.Start==start &&
                        list.Any(g=>g.Id==old.Game.Id && g.Build==old.Game.Build))
                        running[p.Id]=old;
                }
                catch (Exception e) when (e is InvalidOperationException or System.ComponentModel.Win32Exception or NotSupportedException or IOException)
                {
                    if(tracked.TryGetValue(p.Id,out var known)&&list.Any(g=>g.Id==known.Game.Id&&g.Build==known.Game.Build))
                        ambiguous.Add(known.Game.Id);
                }
            }
        for (int depth = 0; depth < 6; depth++)
            foreach (var (id, start) in candidates)
                if (parents.TryGetValue(id, out int parent) && running.TryGetValue(parent, out var owner) && owner.Start <= start)
                    running.TryAdd(id, (owner.Game, start));
        foreach(var (pid,ids) in unresolvedProcesses)
            // A descendant of an explicitly matched manual root is part of
            // that authorized process tree, not a second store installation.
            if(!running.TryGetValue(pid,out var owner)||!owner.Game.Id.StartsWith("local-",StringComparison.Ordinal))
                ambiguous.UnionWith(ids);
        tracked = running;
        ActiveGameCount = running.Values.Select(x => x.Game.Id).Concat(ambiguous).Distinct(StringComparer.Ordinal).Count();
        // Avoid assigning another game's PCM/observations to an arbitrary
        // first match. Both still count as active for profiler exclusion.
        if (ActiveGameCount != 1 || ambiguous.Count>0 || running.Count==0)
        { AmbiguousSession=ActiveGameCount>0;SelectedPid = null; return null; }
        // Process loopback follows descendants of one root. Multiple
        // independent roots (including two instances of the same game) are
        // not equivalent to one process tree; never choose the oldest helper
        // arbitrarily or silently collect only one instance.
        var roots=running.Where(x=>!parents.TryGetValue(x.Key,out int parent)||
            !running.TryGetValue(parent,out var owner)||owner.Start>x.Value.Start).ToArray();
        if(roots.Length!=1){AmbiguousSession=true;SelectedPid=null;return null;}
        SelectedPid=roots[0].Key;
        return roots[0].Value.Game;
    }
    private static int? LinuxParent(int pid)
    {
        try
        {
            string stat=File.ReadAllText("/proc/"+pid.ToString(System.Globalization.CultureInfo.InvariantCulture)+"/stat");
            int end=stat.LastIndexOf(')');
            if(end<0||end+2>=stat.Length)return null;
            string[] fields=stat[(end+2)..].Split(' ',3,StringSplitOptions.RemoveEmptyEntries);
            return fields.Length>1&&int.TryParse(fields[1],out int parent)&&parent>0?parent:null;
        }
        catch(Exception e) when(e is IOException or UnauthorizedAccessException){return null;}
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
