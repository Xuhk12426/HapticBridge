using System.IO;

namespace HapticBridge.UI.ViewModels;

// Only the preference is persisted, never Wi-Fi credentials. Missing settings
// use the approved default; malformed or inaccessible settings fail closed.
internal sealed class NetworkModeStore(string path)
{
    internal static NetworkModeStore ForCurrentUser() => new(Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "HapticBridge", "network-mode.txt"));
    internal ApolloConnectionMode Read()
    {
        try
        {
            using var stream = File.OpenRead(path);
            if (stream.Length > 32) return ApolloConnectionMode.LocalNetwork;
            using var reader = new StreamReader(stream);
            return reader.ReadToEnd().Trim() switch
            {
                nameof(ApolloConnectionMode.Auto) => ApolloConnectionMode.Auto,
                nameof(ApolloConnectionMode.PcHotspot) => ApolloConnectionMode.PcHotspot,
                _ => ApolloConnectionMode.LocalNetwork
            };
        }
        catch (FileNotFoundException) { return ApolloConnectionMode.Auto; }
        catch (DirectoryNotFoundException) { return ApolloConnectionMode.Auto; }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException) { return ApolloConnectionMode.LocalNetwork; }
    }
    internal void Write(ApolloConnectionMode mode)
    {
        if (!Enum.IsDefined(mode)) throw new ArgumentOutOfRangeException(nameof(mode));
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        string temporary = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            using (var stream = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                using var writer = new StreamWriter(stream, leaveOpen: true);
                writer.Write(mode.ToString()); writer.Flush(); stream.Flush(flushToDisk: true);
            }
            File.Move(temporary, path, overwrite: true);
        }
        finally { if (File.Exists(temporary)) File.Delete(temporary); }
    }
}
