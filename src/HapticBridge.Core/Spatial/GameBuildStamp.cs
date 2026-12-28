using System.Security.Cryptography;
using System.Text;

namespace HapticBridge.Core.Spatial;

// Bounded compatibility evidence, not an integrity check of an entire game.
// Only relevant executable, middleware and bank metadata is read; the leading
// and trailing blocks catch common edits even if the launcher version is unchanged.
internal static class GameBuildStamp
{
    internal static string For(string source, string? folder)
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
        var relevant = discovered.Take(12000).Where(Relevant).OrderBy(f => f, StringComparer.Ordinal).Take(513).ToArray();
        Add(discovered.Length == 12001 || relevant.Length == 513 ? "bounded-partial" : "bounded");
        var buffer = new byte[4096];
        foreach (var path in relevant.Take(512))
        {
            var f = new FileInfo(path);
            if (f.LinkTarget != null) continue;
            Add(Path.GetRelativePath(folder, f.FullName).Replace('\\', '/'));
            long length = f.Length, ticks = f.LastWriteTimeUtc.Ticks;
            Add(length.ToString(System.Globalization.CultureInfo.InvariantCulture));
            Add(ticks.ToString(System.Globalization.CultureInfo.InvariantCulture));
            using var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            // Three bounded windows, with full content when the windows
            // overlap. A same-length/same-timestamp middle edit will now
            // invalidate a sample when it hits the midpoint window.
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
        // Keep profile identity below its 128-character schema limit.
        return source[..Math.Min(source.Length, 48)] + "+" + Convert.ToHexString(hash.GetHashAndReset());
    }

    private static bool Relevant(string path)
    {
        var name = Path.GetFileName(path);
        var ext = Path.GetExtension(name).ToLowerInvariant();
        return ext is ".exe" or ".bank" or ".bnk" or ".wem" or ".wav" or ".ogg" ||
            (ext is ".dll" or ".so" or ".dylib" && new[]{"fmod", "wwise", "aksoundengine", "openal", "steamaudio"}
                .Any(prefix => name.Contains(prefix, StringComparison.OrdinalIgnoreCase)));
    }
}
