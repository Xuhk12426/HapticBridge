using System.Security.Cryptography;
using System.Text;

namespace HapticBridge.Core.Spatial;

// Bounded compatibility evidence, not an integrity check of an entire game.
// Only relevant executable, middleware and bank metadata is read; the leading
// and trailing blocks catch common edits even if the launcher version is unchanged.
internal static class GameBuildStamp
{
    internal static string For(string source, string? folder,string? executable=null)
    {
        if (folder == null || !Directory.Exists(folder)) return source;
        Files.PlainDirectory(folder);
        using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        void Add(string text) => hash.AppendData(Encoding.UTF8.GetBytes(text + "\0"));
        // Changing the sampling scope intentionally invalidates older
        // prototype fingerprints rather than pretending compatibility.
        Add("hb-build-stamp-v2");
        Add(source);
        var options = new EnumerationOptions { RecurseSubdirectories = true, MaxRecursionDepth = 4,
            AttributesToSkip = FileAttributes.ReparsePoint, IgnoreInaccessible = true };
        var discovered = Directory.EnumerateFiles(folder, "*", options).Take(12001).ToArray();
        var relevant = discovered.Take(12000).Where(Relevant).OrderBy(f => f, StringComparer.Ordinal).ToArray();
        Add(discovered.Length == 12001 || relevant.Length > 512 ? "bounded-partial" : "bounded");
        var buffer = new byte[4096];
        void Sample(string path)
        {
            var f = new FileInfo(path);
            if (f.LinkTarget != null) throw new IOException("Linked game file changed during inspection.");
            Add(Path.GetRelativePath(folder, f.FullName).Replace('\\', '/'));
            long length = f.Length, ticks = f.LastWriteTimeUtc.Ticks;
            Add(length.ToString(System.Globalization.CultureInfo.InvariantCulture));
            Add(ticks.ToString(System.Globalization.CultureInfo.InvariantCulture));
            using var stream = Files.OpenScopedRead(folder,path,FileShare.ReadWrite|FileShare.Delete);
            // Three bounded windows, with full content when the windows overlap.
            long[] offsets = [0, Math.Max(0,(stream.Length-buffer.Length)/2), Math.Max(0,stream.Length-buffer.Length)];
            foreach (long offset in offsets.Distinct())
            {
                Add(offset.ToString(System.Globalization.CultureInfo.InvariantCulture));
                stream.Position=offset;
                int read=stream.ReadAtLeast(buffer,(int)Math.Min(stream.Length-offset,buffer.Length),false);
                hash.AppendData(buffer.AsSpan(0,read));
            }
            f.Refresh();
            if (!f.Exists || length != f.Length || ticks != f.LastWriteTimeUtc.Ticks)
                throw new IOException("Game files changed during compatibility inspection. Refresh the library.");
        }
        var sampled=relevant.Take(512).ToArray();
        // Full bounded descriptor hash must accompany the executable stamp.
        string descriptor=Path.Combine(folder,AuthorizedGameDescriptor.FileName);
        string[] declaredAssets=[],declaredAdapterAssets=[];
        if(File.Exists(descriptor)){
            Add("hb-effects-descriptor-v1");
            try{using var file=Files.OpenScopedRead(folder,descriptor);
                if(file.Length>32768)Add("oversized-disabled");else {byte[] bytes=new byte[(int)file.Length];file.ReadExactly(bytes);if(file.Length!=bytes.Length)throw new IOException("Descriptor changed");hash.AppendData(SHA256.HashData(bytes));
                    try{var parsed=AuthorizedGameDescriptor.Parse(bytes);declaredAssets=parsed?.AudioAssets??[];declaredAdapterAssets=parsed?.AdapterAssets??[];}catch(System.Text.Json.JsonException){/* invalid declaration remains disabled */}}}
            catch(Exception e)when(e is IOException or InvalidDataException or UnauthorizedAccessException){Add("unreadable-disabled");}
        }
        string ueBuild=Path.Combine(folder,"Engine","Build","Build.version");
        if(File.Exists(ueBuild)){
            Add("hb-ue-build-declaration-v1");
            try{using var file=Files.OpenScopedRead(folder,ueBuild);if(file.Length>16384)Add("oversized-disabled");else {byte[] bytes=new byte[(int)file.Length];file.ReadExactly(bytes);if(file.Length!=bytes.Length)throw new IOException("Engine declaration changed");hash.AppendData(SHA256.HashData(bytes));}}
            catch(Exception e)when(e is IOException or InvalidDataException or UnauthorizedAccessException){Add("unreadable-disabled");}
        }
        // Generated authoring metadata is only advisory, but a changed
        // event ID catalog must invalidate mappings learned against it.
        foreach(var directory in WwiseGeneratedMetadata.Directories(folder,executable).Distinct(StringComparer.Ordinal))
            foreach(string name in new[]{"ProjectInfo.json","Wwise_IDs.h"})
            {
                string path=Path.Combine(directory,name);
                if(!File.Exists(path))continue;
                Add("hb-wwise-generated-metadata-v1");Add(Path.GetRelativePath(folder,path));
                try{
                    using var stream=Files.OpenScopedRead(folder,path);
                    int limit=name=="ProjectInfo.json"?WwiseGeneratedMetadata.ProjectLimit:WwiseGeneratedMetadata.HeaderLimit;
                    if(stream.Length is <1||stream.Length>limit)Add("oversized-disabled");
                    else {byte[] bytes=new byte[(int)stream.Length];stream.ReadExactly(bytes);if(stream.ReadByte()!=-1)throw new IOException("Generated metadata changed");hash.AppendData(SHA256.HashData(bytes));}
                }catch(Exception e)when(e is IOException or InvalidDataException or UnauthorizedAccessException){Add("unreadable-disabled");}
            }
        foreach(string path in sampled)Sample(path);
        // Developer exporters can explicitly declare bounded game-specific
        // audio containers that do not have a standard bank extension.
        if(declaredAssets.Length>0)
        {
            Add("hb-declared-audio-assets-v1");
            foreach(string relative in declaredAssets.Order(StringComparer.Ordinal))
            {
                Add(relative);
                string path=Path.Combine(folder,relative.Replace('/',Path.DirectorySeparatorChar));
                if(!File.Exists(path)){Add("missing");continue;}
                // Even if generic sampling already included it, the declaration
                // is explicit content evidence, not merely a filename hint.
                Sample(path);
            }
        }
        // A developer-exported adapter can change per-effect gain, spectrum
        // or identity handling without changing the game's executable.
        // Explicitly named, installation-scoped adapter artifacts participate
        // in the same bounded build fingerprint as authored audio assets.
        // Old descriptors without this optional declaration remain readable.
        if(declaredAdapterAssets.Length>0)
        {
            Add("hb-declared-adapter-assets-v1");
            foreach(string relative in declaredAdapterAssets.Order(StringComparer.Ordinal))
            {
                Add(relative);
                string path=Path.Combine(folder,relative.Replace('/',Path.DirectorySeparatorChar));
                if(!File.Exists(path)){Add("missing");continue;}
                Sample(path);
            }
        }
        // Preserve the previous stamp for small libraries. In larger games
        // hash inexpensive metadata for every remaining bounded relevant file
        // so a later bank update cannot silently disappear behind the content cap.
        if(relevant.Length>512)
        {
            Add("hb-bounded-tail-metadata-v1");
            foreach(string path in relevant.Skip(512))
            {
                var f=new FileInfo(path);
                if(f.LinkTarget!=null||f.Attributes.HasFlag(FileAttributes.ReparsePoint))
                    throw new IOException("Linked game file changed during inspection.");
                Add(Path.GetRelativePath(folder,f.FullName).Replace('\\','/'));
                Add(f.Length.ToString(System.Globalization.CultureInfo.InvariantCulture));
                Add(f.LastWriteTimeUtc.Ticks.ToString(System.Globalization.CultureInfo.InvariantCulture));
            }
        }
        // A known launch executable is mandatory content evidence even if
        // enumeration or sorting would have omitted it. Do not move it into
        // the prefix and unnecessarily invalidate smaller existing stamps.
        if(executable!=null&&!sampled.Contains(Path.GetFullPath(executable),
            OperatingSystem.IsWindows()?StringComparer.OrdinalIgnoreCase:StringComparer.Ordinal))
        {
            Add("hb-explicit-executable-sample-v1");Sample(Path.GetFullPath(executable));
        }
        // Linux apphosts can remain byte-identical across managed game updates.
        // Include their actual main assembly when present, not a separate mock.
        if(OperatingSystem.IsLinux()&&executable!=null&&!Path.GetExtension(executable).Equals(".exe",StringComparison.OrdinalIgnoreCase))
        {
            string managed=Path.Combine(Path.GetDirectoryName(executable)!,Path.GetFileNameWithoutExtension(executable)+".dll");
            if(File.Exists(managed)&&!sampled.Contains(managed,StringComparer.Ordinal))Sample(managed);
        }
        // Keep profile identity below its 128-character schema limit.
        return source[..Math.Min(source.Length, 48)] + "+" + Convert.ToHexString(hash.GetHashAndReset());
    }

    private static bool Relevant(string path)
    {
        var name = Path.GetFileName(path);
        var ext = Path.GetExtension(name).ToLowerInvariant();
        // Unity's executable can be byte-identical after an Assembly-CSharp
        // or packed resource update, including old .x86 Linux players.
        return name.Equals("Assembly-CSharp.dll",StringComparison.OrdinalIgnoreCase)||
            name.Equals("Assembly-CSharp-firstpass.dll",StringComparison.OrdinalIgnoreCase)||
            name.Equals("globalgamemanagers",StringComparison.OrdinalIgnoreCase)||
            name.Equals("resources.assets",StringComparison.OrdinalIgnoreCase)||
            ext is ".exe" or ".bank" or ".bnk" or ".wem" or ".wav" or ".ogg" or ".wad" or ".pk3" ||
            ((ext is ".dll" or ".so" or ".dylib" || name.Contains(".so.",StringComparison.OrdinalIgnoreCase)) && new[]{"fmod", "wwise", "aksoundengine", "openal", "soft_oal", "steamaudio", "phonon", "xaudio", "unityplayer", "libunity", "ue4editor-core", "unrealeditor-core"}
                .Any(prefix => name.Contains(prefix, StringComparison.OrdinalIgnoreCase)));
    }
}
