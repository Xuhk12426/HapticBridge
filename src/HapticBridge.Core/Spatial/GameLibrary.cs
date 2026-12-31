using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace HapticBridge.Core.Spatial;

public sealed record Game(string Id, string Title, string? Launch, string Build)
{
    public string? Folder {get;init;}
    public string? ExecutablePath {get;init;}
    internal string? Manifest { get; init; }
    internal string? SourceBuild { get; init; }
    internal string[]? AmbiguousFolders { get; init; }

    // Re-read only the identity fields. Launchers rewrite playtime and other unrelated fields.
    public void RequireCurrentBuild()
    {
        if(AmbiguousFolders is {Length:>0})throw new IOException("Multiple conflicting game installations found. Register the intended executable manually.");
        if (Id.StartsWith("local-", StringComparison.Ordinal))
        {
            if (Launch == null || Manual(Launch) != this)
                throw new IOException("Executable changed. Re-add the game.");
            return;
        }
        if (Manifest == null) return;
        if (string.IsNullOrWhiteSpace(SourceBuild ?? Build)) throw new IOException("No verified build in launcher manifest.");
        if (Id.StartsWith("steam-", StringComparison.Ordinal))
        {
            if (new FileInfo(Manifest) is not { Exists: true, Length: <= 1048576, LinkTarget: null })
                throw new IOException("Steam manifest unavailable.");
            var text = Encoding.UTF8.GetString(Files.ReadBounded(Manifest,1048576));
            string Field(string key) => Regex.Match(text, "\"" + key + "\"\\s+\"([^\"]{1,256})\"").Groups[1].Value;
            if ("steam-" + Field("appid") == Id && Field("buildid") == (SourceBuild ?? Build) &&
                Folder != null && Field("installdir") == Path.GetFileName(Folder) && Directory.Exists(Folder) &&
                GameBuildStamp.For(Field("buildid"), Folder) == Build) return;
        }
        else if (Id.StartsWith("epic-", StringComparison.Ordinal))
        {
            var data = Files.Load<JsonElement>(Manifest);
            if (data.ValueKind == JsonValueKind.Object && Folder != null && ExecutablePath != null &&
                data.TryGetProperty("LaunchExecutable", out var launchField) && launchField.ValueKind == JsonValueKind.String &&
                launchField.GetString() is { Length: > 0 } relative &&
                string.Equals(Path.GetFullPath(relative, Folder), ExecutablePath, StringComparison.OrdinalIgnoreCase) &&
                File.Exists(ExecutablePath) &&
                data.GetProperty("AppVersionString").GetString() == (SourceBuild ?? Build) &&
                data.GetProperty("InstallLocation").GetString() == Folder && Directory.Exists(Folder) &&
                "com.epicgames.launcher://apps/" + data.GetProperty("AppName").GetString() + "?action=launch&silent=true" == Launch &&
                GameBuildStamp.For(SourceBuild ?? Build, Folder, ExecutablePath) == Build)
            {
                using var verified=Files.OpenScopedRead(Folder,ExecutablePath,FileShare.ReadWrite|FileShare.Delete);
                return;
            }
        }
        throw new IOException("Installation changed. Restart to rescan and validate the new build.");
    }
    public override string ToString() => Title;
    public static Game Desktop => new("desktop", "Desktop / controller only", null, "");
    public static Game Manual(string path)
    {
        var file = ManualPath(path);
        if (!file.Exists || file.LinkTarget != null || (file.Attributes&FileAttributes.ReparsePoint)!=0)
            throw new InvalidDataException("Choose a local game executable.");
        string version = file.LastWriteTimeUtc.Ticks.ToString() + "-" + file.Length;
        return new(ManualId(file), file.Name, file.FullName, GameBuildStamp.For(version, file.DirectoryName, file.FullName))
        { Folder = file.DirectoryName, ExecutablePath = file.FullName, SourceBuild = version };
    }
    private static FileInfo ManualPath(string path)
    {
        var file=new FileInfo(path);
        if(!Path.IsPathFullyQualified(path)||new Uri(file.FullName).IsUnc)
            throw new InvalidDataException("Choose a local game executable.");
        if(file.Extension.Equals(".exe",StringComparison.OrdinalIgnoreCase))return file;
        // A native ELF game can be registered in the Linux qualification lab.
        // The shipping Windows game picker still accepts only local .exe files.
        if(!OperatingSystem.IsLinux()||!file.Exists||file.LinkTarget!=null||(file.Attributes&FileAttributes.ReparsePoint)!=0||
           (File.GetUnixFileMode(file.FullName)&(UnixFileMode.UserExecute|UnixFileMode.GroupExecute|UnixFileMode.OtherExecute))==0)
            throw new InvalidDataException("Choose a local game executable.");
        using(var stream=Files.OpenScopedRead(file.DirectoryName!,file.FullName)){
            Span<byte> header=stackalloc byte[4];
            if(stream.ReadAtLeast(header,4,false)!=4||!header.SequenceEqual(new byte[]{0x7f,0x45,0x4c,0x46}))
                throw new InvalidDataException("Choose a local ELF game executable.");
        }
        return file;
    }
    private static string ManualId(FileInfo file)=>"local-"+Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(OperatingSystem.IsLinux()&&!file.Extension.Equals(".exe",StringComparison.OrdinalIgnoreCase)?file.FullName:file.FullName.ToUpperInvariant())));
    // Keep the original identity visible when its path becomes unavailable.
    // No profile can activate because the current build cannot be validated.
    internal static Game UnavailableManual(string path)
    {
        var file=ManualPath(path);
        return new(ManualId(file),file.Name+" (unavailable)",file.FullName,"");
    }

}

public static class GameLibrary
{
    public static IEnumerable<Game> Steam(string root)
    {
        if (string.IsNullOrWhiteSpace(root)) yield break;
        var folders = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { root };
        var index = Path.Combine(root, "steamapps", "libraryfolders.vdf");
        string? libraries=null;
        try{if(File.Exists(index))libraries=Encoding.UTF8.GetString(Files.ReadBounded(index,1048576));}
        catch(Exception e) when(e is IOException or UnauthorizedAccessException or InvalidDataException){}
        if (libraries!=null)
            foreach (Match m in Regex.Matches(libraries, "\"path\"\\s+\"([^\"]+)\""))
            {
                var folder = m.Groups[1].Value.Replace(@"\\", @"\");
                if (Path.IsPathFullyQualified(folder) && !folder.StartsWith(@"\") && !folder.StartsWith("//"))
                    folders.Add(folder);
            }
        var found = new Dictionary<uint,Game>();
        var ambiguous = new HashSet<uint>();
        foreach (var folder in folders.Take(64))
        {
            var apps = Path.Combine(folder, "steamapps");
            if (!Directory.Exists(apps)) continue;
            foreach (var file in Directory.EnumerateFiles(apps, "appmanifest_*.acf").Take(5000))
            {
                string manifest;
                try
                {
                    if (new FileInfo(file) is not { Exists:true, Length:<=1048576, LinkTarget:null }) continue;
                    manifest=Encoding.UTF8.GetString(Files.ReadBounded(file,1048576));
                }
                catch (Exception e) when (e is IOException or UnauthorizedAccessException or InvalidDataException) {continue;}
                string Field(string key) => Regex.Match(manifest, "\"" + key + "\"\\s+\"([^\"]{1,256})\"").Groups[1].Value;
                if (uint.TryParse(Field("appid"), out var id) && id > 0 && Field("name") is { Length: > 0 } name &&
                    Path.GetFileName(file) == $"appmanifest_{id}.acf")
                {
                    string dir=Field("installdir");
                    string? location = dir.Length>0 && dir is not ("." or "..") && dir.IndexOfAny(['/', '\\', ':'])<0 ?
                        Path.Combine(apps,"common",dir):null;
                    string version = Field("buildid");
                    Game game;
                    try { game = new($"steam-{id}", Catalog.SafeTitle(name,$"Steam {id}"), $"steam://rungameid/{id}", GameBuildStamp.For(version, location))
                        { Manifest = file, Folder = location, SourceBuild = version }; }
                    catch (Exception e) when (e is IOException or UnauthorizedAccessException) { continue; }
                    // A stale manifest from an old library must not shadow a
                    // later existing installation. Don't infer an executable
                    // or choose between two valid competing installs by title.
                    if(ambiguous.Contains(id))
                    {
                        if(game.Folder!=null && Directory.Exists(game.Folder))
                        {
                            var prior=found[id];
                            found[id]=prior with {AmbiguousFolders=[..prior.AmbiguousFolders!,game.Folder]};
                        }
                        continue;
                    }
                    bool available=game.Folder!=null && Directory.Exists(game.Folder);
                    if(!found.TryGetValue(id,out var existing))found[id]=game;
                    else
                    {
                        bool existingAvailable=existing.Folder!=null && Directory.Exists(existing.Folder);
                        if(!existingAvailable && available)found[id]=game;
                        else if(existingAvailable && available && !string.Equals(existing.Folder,game.Folder,StringComparison.OrdinalIgnoreCase))
                        {
                            // Preserve the launch identity but require manual
                            // resolution before inspecting or profiling a folder.
                            ambiguous.Add(id);
                            found[id]=existing with {Folder=null,ExecutablePath=null,Build="",AmbiguousFolders=[existing.Folder!,game.Folder!]};
                        }
                    }
                }
            }
        }
        foreach(var game in found.Values) yield return game;
    }
}

public sealed class ProfileStore(string root)
{
    private static void CheckId(string id)
    {
        if (!Regex.IsMatch(id, @"\A[a-z0-9A-F-]{1,80}\z")) throw new InvalidDataException("Invalid profile identity.");
    }
    private string Location(string id){CheckId(id);return Path.Combine(root,id+".json");}
    internal FileStream AcquireJob(string id)
    {
        CheckId(id);
        Files.EnsureDirectory(root);
        try {return Files.ExclusiveLease(root,id+".profile-job.lock");}
        catch(IOException e){throw new IOException("A profiling or recovery job already owns this profile, or its lease is unavailable. Retry after it finishes.",e);}
    }
    private sealed class ProfileLease(Mutex mutex):IDisposable
    {
        public void Dispose(){mutex.ReleaseMutex();mutex.Dispose();}
    }
    private ProfileLease Enter(string id)
    {
        CheckId(id);
        string scope=Files.EnsureDirectory(root);
        string identity=OperatingSystem.IsWindows()?scope.ToUpperInvariant():scope;
        string name="HapticBridge.ProfileStore."+Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(identity+"|"+(OperatingSystem.IsWindows()?id.ToUpperInvariant():id))));
        var mutex=new Mutex(false,name);
        try
        {
            try{if(!mutex.WaitOne(TimeSpan.FromSeconds(2)))throw new IOException("Profile storage is busy. Retry.");}
            catch(AbandonedMutexException){}
            return new ProfileLease(mutex);
        }
        catch{mutex.Dispose();throw;}
    }

    public void Forget(string id)
    {
        using var job=AcquireJob(id);
        using (Enter(id))
            foreach(string suffix in new[]{".json",".json.bak",".knowledge",".checkpoint",".commit",".commit.invalid",".settings"})
                File.Delete(Path.Combine(root,id+suffix));
    }

    public SpatialProfile? Load(string id, bool previous = false)
    {
        var file = Location(id) + (previous ? ".bak" : "");
        if (!File.Exists(file)) return null;
        var bytes=Files.ReadBounded(file,SpatialProfile.MaxProfileBytes);
        var profile=SpatialProfile.Parse(Encoding.UTF8.GetString(bytes));
        if (profile.GameId != null && profile.GameId != id) throw new InvalidDataException("Profile belongs to another game.");
        return profile;
    }

    public void Save(string id, SpatialProfile profile)
    {
        using (Enter(id)) SaveCore(id, profile);
    }

    // Serialize compare, journal preparation and atomic replacement across
    // cooperating processes. The asynchronous profiling job also holds its
    // file lease; explicit manual profile saves can still invalidate its CAS.
    internal void SaveIfUnchanged(string id, SpatialProfile profile, string expected, Action beforeReplace)
    {
        using (Enter(id))
        {
            if (Fingerprint(Load(id)) != expected) throw new IOException("Active profile changed. Re-run.");
            beforeReplace();
            SaveCore(id, profile);
        }
    }

    // Only a fresh isolated legacy research job uses this path. No prior
    // profile is replaced. Guard both sides of durable replacement; if a
    // grant is revoked during the write, discard only that exact candidate.
    internal void SaveFreshResearchIfUnchanged(string id,SpatialProfile profile,string expected,Action beforeReplace,Action afterReplace)
    {
        if(!File.Exists(Path.Combine(root,"liquid-research-root.json")))throw new InvalidOperationException("Fresh research profile root marker required");
        using(Enter(id))
        {
            if(expected!=Fingerprint(null)||Load(id)!=null||Load(id,true)!=null)
                throw new IOException("Legacy research requires a fresh isolated profile");
            beforeReplace();
            try{SaveCore(id,profile);afterReplace();}
            catch{if(Fingerprint(Load(id))==Fingerprint(profile)&&Load(id,true)==null)File.Delete(Location(id));throw;}
        }
    }
    internal void DiscardFreshResearchResult(string id,string candidateFingerprint,OpenAL123ResearchScope? scope=null)
    {
        if(!Directory.Exists(root))return; // never recreate a purged research root
        // A revoked scope cannot revalidate its grant, but its exact private
        // cache/root path still binds cleanup to this already authorized job.
        if(scope!=null)scope.RequireCachePath(Path.Combine(root,"cache"));
        else if(!File.Exists(Path.Combine(root,"liquid-research-root.json")))throw new InvalidOperationException("Marked research namespace required for cleanup");
        using(Enter(id))
        {
            var current=Load(id);
            if(Load(id,true)!=null||current!=null&&Fingerprint(current)!=candidateFingerprint)return;
            // Fresh marked research root only. Never erase another profile.
            if(current!=null)File.Delete(Location(id));
            foreach(string suffix in new[]{".knowledge",".checkpoint",".commit",".commit.invalid"})File.Delete(Path.Combine(root,id+suffix));
        }
    }

    // Keep profile identity stable while dependent knowledge/receipts commit.
    // This lock is never acquired from the audio path.
    internal bool WithCurrent(string id, string expected, Action action)
    {
        using (Enter(id))
        {
            if (Fingerprint(Load(id)) != expected) return false;
            action();
            return true;
        }
    }

    internal static string Fingerprint(SpatialProfile? profile) =>
        Convert.ToHexString(SHA256.HashData(JsonSerializer.SerializeToUtf8Bytes(profile, SpatialProfile.Options)));

    private void SaveCore(string id, SpatialProfile profile)
    {
        var path = Location(id);
        if (profile.GameId != null && profile.GameId != id) throw new InvalidDataException("Profile belongs to another game.");
        Files.EnsureDirectory(root);
        static bool Linked(string file)
        {
            var info=new FileInfo(file);
            return info.LinkTarget!=null || (info.Exists&&(info.Attributes&FileAttributes.ReparsePoint)!=0);
        }
        if(Linked(path) || Linked(path+".bak"))
            throw new IOException("Linked profiles are not supported.");
        var data = JsonSerializer.SerializeToUtf8Bytes(profile, SpatialProfile.Options);
        if(data.Length>SpatialProfile.MaxProfileBytes)throw new InvalidDataException("Profile exceeds byte budget");
        SpatialProfile.Parse(Encoding.UTF8.GetString(data));
        if (File.Exists(path) && new FileInfo(path).Length == data.Length && Files.ReadBounded(path,SpatialProfile.MaxProfileBytes).AsSpan().SequenceEqual(data)) return;
        Directory.CreateDirectory(root);
        var temp = path + "." + Guid.NewGuid().ToString("N");
        bool ownsTemp=false;
        try
        {
            using (var stream = new FileStream(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                ownsTemp=true;
                stream.Write(data);
                stream.Flush(true);
            }
            if (File.Exists(path)) File.Replace(temp, path, path + ".bak");
            else File.Move(temp, path);
        }
        finally { if(ownsTemp)File.Delete(temp); }
    }
}
