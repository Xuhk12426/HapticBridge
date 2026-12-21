using Microsoft.Win32;
using System.Security.Cryptography;
using HapticBridge.Integrations.VIIPER;

namespace HapticBridge.Setup.PcSetup;

public sealed partial class PcSetupService
{
    internal static readonly string[] ManagedFiles = ["viiper.exe", "licenses.txt", "LICENSE.txt",
        "VIIPER-SYSTRAY-NOTICE.md", "VIIPER-SYSTRAY-LICENSE.txt", "VIIPER-WDL-NOTICE.txt", "BUILD-INFO.json"];

    static string StatePath(string name) => Path.Combine(Path.GetDirectoryName(ViiperInstallation.ManagedDirectory)!, name);

    static FileStream AcquireSetupLock()
    {
        Directory.CreateDirectory(StatePath(""));
        try { return File.Open(StatePath("setup.lock"), FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None); }
        catch (IOException e) { throw new IOException("Another setup may be running. Close it and retry. " + e.Message, e); }
    }

    static string Boot => Registry.GetValue(
        @"HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management\PrefetchParameters",
        "BootId", null)?.ToString() ?? "unknown";

    internal static bool RestartPending(string marker, string bootId, long uptime, long now)
    {
        var parts = marker.Split('|');
        if (parts[0] != "unknown" && bootId != "unknown") return parts[0] == bootId;
        return parts.Length != 2 || !long.TryParse(parts[1], out var when) || now - uptime <= when;
    }

    static void MarkRestart(string id) =>
        File.WriteAllText(StatePath(id + ".restart"), $"{Boot}|{DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()}");

    static IEnumerable<string> Digests(string root)
    {
        foreach (string name in ManagedFiles)
        {
            using var file = File.OpenRead(Path.Combine(root, name));
            yield return Convert.ToHexString(SHA256.HashData(file));
        }
    }

    internal static bool Complete(string root)
    {
        if (!ManagedFiles.All(name => new FileInfo(Path.Combine(root, name)) is { Exists: true, Length: > 0 })) return false;
        var manifest = Path.Combine(root, "contents.sha256");
        return !File.Exists(manifest) || File.ReadAllLines(manifest).SequenceEqual(Digests(root));
    }

    internal static void ReplaceDirectory(string staging, string root)
    {
        if (!Complete(staging)) throw new InvalidDataException("Incomplete VIIPER staging directory.");
        var backup = root + ".previous-" + Guid.NewGuid().ToString("N");
        bool existing = Directory.Exists(root);
        if (existing)
        {
            if (File.GetAttributes(root).HasFlag(FileAttributes.ReparsePoint))
                throw new IOException("Linked VIIPER directory. Review it manually.");
            foreach (var file in Directory.EnumerateFiles(root))
                using (File.Open(file, FileMode.Open, FileAccess.Read, FileShare.None)) { }
            Directory.Move(root, backup);
        }
        try { Directory.Move(staging, root); }
        catch
        {
            if (existing && !Directory.Exists(root)) Directory.Move(backup, root);
            throw;
        }
        // Preserve unknown files and rollback copies. Only discard our verified abandoned stages.
        foreach (var path in Directory.EnumerateDirectories(Path.GetDirectoryName(root)!, Path.GetFileName(root) + ".stage-*"))
        {
            try
            {
                if (Guid.TryParseExact(path.Split(".stage-")[^1], "N", out _) &&
                    !File.GetAttributes(path).HasFlag(FileAttributes.ReparsePoint) &&
                    File.Exists(Path.Combine(path, "contents.sha256")) && Complete(path) &&
                    Directory.GetFileSystemEntries(path).Length == ManagedFiles.Length + 1)
                    Directory.Delete(path, true);
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }

    static bool DriverPresent(RegistryKey key) => DriverPresent(key, out _);

    static bool DriverPresent(RegistryKey key, out string? version)
    {
        version = null;
        if (key.GetValue("Start") is not int start || start is < 0 or > 3 ||
            key.GetValue("ImagePath") is not string path) return false;
        path = Environment.ExpandEnvironmentVariables(path.Trim('"'));
        if (path.StartsWith(@"\SystemRoot\", StringComparison.OrdinalIgnoreCase)) path = path[12..];
        path = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows), path);
        if (!File.Exists(path)) return false;
        version = System.Diagnostics.FileVersionInfo.GetVersionInfo(path).FileVersion;
        return true;
    }
}
