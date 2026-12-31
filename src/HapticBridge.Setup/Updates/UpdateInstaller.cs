using System.Diagnostics;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text.Json;

namespace HapticBridge.Setup.Updates;

/// <summary>Transactional, recoverable installation of a staged Windows package.</summary>
public sealed class UpdateInstaller
{
    public const string PhaseStaged = "staged";
    public const string PhaseApplied = "applied";
    public const string AppliedTimeout = "90";
    public const string LockName = "lock.json";
    public const string StateName = "transaction.json";
    public const string HeartbeatName = "heartbeat.json";

    /// <summary>Launches the new UI and returns its process id.</summary>
    public delegate int Launcher(string executable, string arguments);

    /// <summary>Proves the installed app started and reports healthy. Returns true when healthy.</summary>
    public delegate Task<bool> HealthProbe(DateTime appliedUtc);

    public string InstallDir { get; }
    public string UpdateRoot { get; }
    public int SelfProcessId { get; }

    private int? _expectedPid;
    private readonly Launcher _launcher;
    private readonly HealthProbe _healthProbe;

    public UpdateInstaller(string installDir, string updateRoot, Launcher? launcher = null, HealthProbe? healthProbe = null, int selfProcessId = -1)
    {
        InstallDir = installDir;
        UpdateRoot = updateRoot;
        _launcher = launcher ?? DefaultLauncher;
        _healthProbe = healthProbe ?? DefaultHealthProbe;
        SelfProcessId = selfProcessId < 0 ? Environment.ProcessId : selfProcessId;
    }

    public string StagingDir => Path.Combine(UpdateRoot, "staging");
    public string BackupDir => Path.Combine(UpdateRoot, "backup");
    public string StatePath => Path.Combine(UpdateRoot, StateName);
    public string LockPath => Path.Combine(UpdateRoot, LockName);
    public string HeartbeatPath => Path.Combine(UpdateRoot, HeartbeatName);

    /// <summary>True when the running installation directory accepts writes without elevation.</summary>
    public bool InstallDirWritable()
    {
        try
        {
            string probe = Path.Combine(InstallDir, ".hb-write-probe");
            File.WriteAllText(probe, string.Empty);
            File.Delete(probe);
            return true;
        }
        catch (Exception)
        {
            return false;
        }
    }

    /// <summary>Prevents simultaneous updates. Returns false when another live updater holds the lock.</summary>
    public bool TryAcquireLock()
    {
        Directory.CreateDirectory(UpdateRoot);
        if (File.Exists(LockPath))
        {
            try
            {
                JsonDocument lockDoc = JsonDocument.Parse(File.ReadAllText(LockPath));
                int pid = lockDoc.RootElement.TryGetProperty("pid", out JsonElement pidElement) && pidElement.TryGetInt32(out int value) ? value : 0;
                long started = lockDoc.RootElement.TryGetProperty("startedUtc", out JsonElement startedElement) && startedElement.TryGetInt64(out long startedValue) ? startedValue : 0;
                bool fresh = started > 0 &&
                    (DateTime.UtcNow - DateTimeOffset.FromUnixTimeSeconds(started).UtcDateTime).TotalMinutes < 30;
                if (fresh && IsProcessAlive(pid)) return false;
            }
            catch (Exception)
            {
                // Malformed or unreadable lock: treat as stale and reclaim.
            }
        }
        File.WriteAllText(LockPath, JsonSerializer.Serialize(new { pid = SelfProcessId, startedUtc = DateTimeOffset.UtcNow.ToUnixTimeSeconds() }));
        return true;
    }

    public void ReleaseLock()
    {
        try { File.Delete(LockPath); } catch (Exception) { }
    }

    private static bool IsProcessAlive(int pid)
    {
        if (pid <= 0) return false;
        try { using Process process = Process.GetProcessById(pid); return !process.HasExited; }
        catch (ArgumentException) { return false; }
        catch (Exception) { return false; }
    }

    /// <summary>Extracts a zip safely: no absolute paths, traversal, symlinks or reparse points; everything stays in staging.</summary>
    public static IReadOnlyList<string> SafeExtract(string zipPath, string stagingDir)
    {
        string root = Path.GetFullPath(stagingDir);
        Directory.CreateDirectory(stagingDir);
        List<string> files = new List<string>();
        using ZipArchive archive = ZipFile.OpenRead(zipPath);
        foreach (ZipArchiveEntry entry in archive.Entries)
        {
            string name = entry.FullName.Replace('\\', '/');
            if (name.Length == 0) continue;
            if (name.StartsWith('/') || Path.IsPathRooted(name) || name.Contains("..", StringComparison.Ordinal))
                throw new InvalidDataException("The package contains an unsafe path.");
            int external = entry.ExternalAttributes;
            bool unixSymlink = ((external >> 16) & 0xF000) == 0xA000;
            bool windowsReparse = (external & 0x400) != 0;
            if (unixSymlink || windowsReparse)
                throw new InvalidDataException("The package contains a symlink or reparse point.");
            string target = Path.GetFullPath(Path.Combine(stagingDir, name));
            if (!target.StartsWith(root + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase) &&
                !string.Equals(target, root, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("The package contains a path outside the staging directory.");
            if (name.EndsWith('/'))
            {
                Directory.CreateDirectory(target);
                continue;
            }
            Directory.CreateDirectory(Path.GetDirectoryName(target)!);
            using Stream source = entry.Open();
            using FileStream destination = File.Create(target);
            source.CopyTo(destination);
            files.Add(name);
        }
        foreach (string file in Directory.GetFiles(stagingDir, "*", SearchOption.AllDirectories))
        {
            if ((new FileInfo(file).Attributes & FileAttributes.ReparsePoint) != 0)
                throw new InvalidDataException("The package contains a symlink or reparse point.");
        }
        return files;
    }

    /// <summary>Validates the staged package before any installation action.</summary>
    public static (bool Ok, string Reason) ValidatePackage(string stagingDir)
    {
        if (!File.Exists(Path.Combine(stagingDir, "HapticBridge.exe")))
            return (false, "The package is missing HapticBridge.exe.");
        if (!File.Exists(Path.Combine(stagingDir, "HapticBridge.runtimeconfig.json")))
            return (false, "The package is missing its runtime configuration.");
        return UpdateSignature.VerifyPackage(stagingDir);
    }

    private sealed class StagingLease : IDisposable
    {
        internal readonly List<FileStream> Handles = new();
        internal readonly List<string> Files = new();

        internal void Open(string root, string directory)
        {
            if ((File.GetAttributes(directory) & FileAttributes.ReparsePoint) != 0)
                throw new InvalidDataException("The staging directory is a reparse point.");
            foreach (string path in Directory.EnumerateFileSystemEntries(directory))
            {
                FileAttributes attributes = File.GetAttributes(path);
                if ((attributes & FileAttributes.ReparsePoint) != 0)
                    throw new InvalidDataException("The package contains a reparse point.");
                if ((attributes & FileAttributes.Directory) != 0) Open(root, path);
                else
                {
                    Handles.Add(new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read));
                    Files.Add(Path.GetRelativePath(root, path));
                }
            }
        }

        public void Dispose()
        {
            foreach (FileStream handle in Handles) handle.Dispose();
        }
    }

    /// <summary>Stops HapticBridge-owned processes, then waits for their file handles to close.</summary>
    public bool StopOwnedProcesses()
    {
        foreach (Process process in Process.GetProcesses())
        {
            try
            {
                if (process.Id == SelfProcessId) continue;
                if (!OwnedByInstall(process)) continue;
                try { process.CloseMainWindow(); } catch (Exception) { }
            }
            catch (Exception) { }
        }
        DateTime deadline = DateTime.UtcNow.AddSeconds(10);
        while (DateTime.UtcNow < deadline)
        {
            List<int> remaining = new List<int>();
            foreach (Process process in Process.GetProcesses())
            {
                try
                {
                    if (process.Id != SelfProcessId && OwnedByInstall(process))
                        remaining.Add(process.Id);
                }
                catch (Exception) { }
            }
            if (remaining.Count == 0) return true;
            Thread.Sleep(250);
        }
        return false;
    }

    /// <summary>True only for HapticBridge processes whose executable lives inside this installation directory.</summary>
    private bool OwnedByInstall(Process process)
    {
        try
        {
            string? path = process.MainModule?.FileName;
            return path != null
                && string.Equals(Path.GetDirectoryName(path), Path.TrimEndingDirectorySeparator(InstallDir), StringComparison.OrdinalIgnoreCase)
                && process.ProcessName.StartsWith("HapticBridge", StringComparison.OrdinalIgnoreCase);
        }
        catch (Exception) { return false; }
    }

    /// <summary>Waits for previously running processes to exit, bounded; kills stragglers.</summary>
    public void WaitForPreviousExit(int previousPid, TimeSpan timeout)
    {
        DateTime deadline = DateTime.UtcNow + timeout;
        while (DateTime.UtcNow < deadline && IsProcessAlive(previousPid)) Thread.Sleep(200);
        if (IsProcessAlive(previousPid))
        {
            try { using Process process = Process.GetProcessById(previousPid); process.Kill(); } catch (Exception) { }
        }
    }

    /// <summary>Backs up every installation file that will be replaced, preserving user data outside the install directory. Returns false when a file is locked.</summary>
    public bool BackupInstallFiles(IReadOnlyList<string> relativeFiles)
    {
        if (Directory.Exists(BackupDir)) Directory.Delete(BackupDir, true);
        Directory.CreateDirectory(BackupDir);
        foreach (string relative in relativeFiles)
        {
            string target = Path.Combine(InstallDir, relative);
            if (!File.Exists(target)) continue;
            string backup = Path.Combine(BackupDir, relative);
            Directory.CreateDirectory(Path.GetDirectoryName(backup)!);
            try { File.Move(target, backup, overwrite: true); }
            catch (IOException) { return false; }
        }
        return true;
    }

    /// <summary>Copies staged files over the installation, retrying briefly while handles are locked.</summary>
    public bool ReplaceInstallFiles(IReadOnlyList<string> relativeFiles)
    {
        foreach (string relative in relativeFiles)
        {
            string source = Path.Combine(StagingDir, relative);
            string target = Path.Combine(InstallDir, relative);
            Directory.CreateDirectory(Path.GetDirectoryName(target)!);
            bool copied = false;
            for (int attempt = 0; attempt < 3 && !copied; attempt++)
            {
                try
                {
                    File.Copy(source, target, overwrite: true);
                    copied = true;
                }
                catch (IOException)
                {
                    Thread.Sleep(500);
                }
            }
            if (!copied) return false;
        }
        return true;
    }

    /// <summary>Restores backup files over the installation after a failed replacement or failed startup.</summary>
    public bool RestoreBackup()
    {
        if (!Directory.Exists(BackupDir)) return true;
        foreach (string file in Directory.GetFiles(BackupDir, "*", SearchOption.AllDirectories))
        {
            string relative = Path.GetRelativePath(BackupDir, file);
            string target = Path.Combine(InstallDir, relative);
            Directory.CreateDirectory(Path.GetDirectoryName(target)!);
            try { File.Copy(file, target, overwrite: true); }
            catch (IOException) { return false; }
        }
        return true;
    }

    public void WriteState(string phase, string version)
    {
        Directory.CreateDirectory(UpdateRoot);
        File.WriteAllText(StatePath, JsonSerializer.Serialize(new
        {
            phase,
            version,
            installDir = InstallDir,
            stagingDir = StagingDir,
            backupDir = BackupDir,
            startedUtc = DateTime.UtcNow,
        }));
    }

    public static TransactionState? ReadState(string statePath)
    {
        try
        {
            if (!File.Exists(statePath)) return null;
            JsonDocument document = JsonDocument.Parse(File.ReadAllText(statePath));
            return new TransactionState(
                document.RootElement.TryGetProperty("phase", out JsonElement phase) ? phase.GetString() ?? string.Empty : string.Empty,
                document.RootElement.TryGetProperty("version", out JsonElement version) ? version.GetString() ?? string.Empty : string.Empty,
                document.RootElement.TryGetProperty("installDir", out JsonElement install) ? install.GetString() ?? string.Empty : string.Empty,
                document.RootElement.TryGetProperty("backupDir", out JsonElement backup) ? backup.GetString() ?? string.Empty : string.Empty);
        }
        catch (Exception) { return null; }
    }

    public sealed class TransactionState
    {
        public string Phase { get; }
        public string Version { get; }
        public string InstallDir { get; }
        public string BackupDir { get; }
        public TransactionState(string phase, string version, string installDir, string backupDir)
        {
            Phase = phase; Version = version; InstallDir = installDir; BackupDir = backupDir;
        }
    }

    /// <summary>Headless apply run by the external updater process: wait, stop, backup, replace, launch, health-check, commit or roll back.</summary>
    public async Task<bool> ApplyAsync(string version, CancellationToken cancellationToken = default)
    {
        using StagingLease lease = new();
        try
        {
            lease.Open(StagingDir, StagingDir);
            if (!ValidatePackage(StagingDir).Ok) return false;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or CryptographicException)
        {
            return false;
        }
        IReadOnlyList<string> files = lease.Files;
        if (files.Count == 0) return false;
        if (!StopOwnedProcesses()) return false;
        cancellationToken.ThrowIfCancellationRequested();
        WriteState(PhaseApplied, version);
        if (!BackupInstallFiles(files))
        {
            RestoreBackup();
            File.Delete(StatePath);
            return false;
        }
        if (!ReplaceInstallFiles(files))
        {
            RestoreBackup();
            WriteState("rolledback", version);
            File.Delete(StatePath);
            return false;
        }
        bool healthy = false;
        try
        {
            DateTime appliedUtc = DateTime.UtcNow;
            _expectedPid = _launcher(Path.Combine(InstallDir, "HapticBridge.exe"), "--update-health-check");
            for (int attempt = 0; attempt < 30; attempt++)
            {
                cancellationToken.ThrowIfCancellationRequested();
                healthy = await _healthProbe(appliedUtc).ConfigureAwait(false);
                if (healthy) break;
                await Task.Delay(1000, cancellationToken).ConfigureAwait(false);
            }
        }
        catch (Exception ex) when (ex is OperationCanceledException or IOException or
            UnauthorizedAccessException or System.ComponentModel.Win32Exception or InvalidOperationException)
        {
            // The new app never confirmed startup. Preserve the backup until restored.
        }
        if (healthy)
        {
            WriteState("committed", version);
            File.Delete(StatePath);
            if (Directory.Exists(BackupDir)) Directory.Delete(BackupDir, true);
            return true;
        }
        if (StopOwnedProcesses() && RestoreBackup()) File.Delete(StatePath);
        return false;
    }

    private static int DefaultLauncher(string executable, string arguments)
    {
        ProcessStartInfo start = new ProcessStartInfo(executable, arguments)
        {
            UseShellExecute = false,
            WorkingDirectory = Path.GetDirectoryName(executable)!,
        };
        using Process process = Process.Start(start)!;
        return process.Id;
    }

    private Task<bool> DefaultHealthProbe(DateTime appliedUtc) => ReadHeartbeat(appliedUtc, _expectedPid);

    internal Task<bool> ReadHeartbeat(DateTime appliedUtc, int? expectedPid)
    {
        try
        {
            if (!File.Exists(HeartbeatPath)) return Task.FromResult(false);
            using JsonDocument document = JsonDocument.Parse(File.ReadAllText(HeartbeatPath));
            var root = document.RootElement;
            if (expectedPid.HasValue && root.GetProperty("pid").GetInt32() != expectedPid.Value)
                return Task.FromResult(false);
            if (root.TryGetProperty("utcTicks", out var ticks))
                return Task.FromResult(new DateTime(ticks.GetInt64(), DateTimeKind.Utc) >= appliedUtc);
            long beat = document.RootElement.TryGetProperty("utc", out JsonElement value) && value.TryGetInt64(out long seconds) ? seconds : 0;
            if (beat <= 0) return Task.FromResult(false);
            return Task.FromResult(DateTimeOffset.FromUnixTimeSeconds(beat).UtcDateTime >= appliedUtc);
        }
        catch (Exception) { return Task.FromResult(false); }
    }

    /// <summary>Headless entry for the external updater process: applies the staged transaction, then exits.</summary>
    public static async Task<bool> ApplyFromStateAsync(string installDir, string updateRoot)
    {
        UpdateInstaller installer = new UpdateInstaller(installDir, updateRoot);
        TransactionState? state = ReadState(installer.StatePath);
        if (state == null || state.Phase != PhaseStaged) return false;
        try { return await installer.ApplyAsync(state.Version).ConfigureAwait(false); }
        finally { installer.ReleaseLock(); }
    }

    /// <summary>Recovers leftover transaction state at startup: staged means nothing was installed; applied needs a health check or rollback.</summary>
    public static async Task RecoverAsync(string installDir, string updateRoot, Launcher? launcher = null, HealthProbe? healthProbe = null)
    {
        UpdateInstaller installer = new UpdateInstaller(installDir, updateRoot, launcher, healthProbe);
        TransactionState? state = ReadState(installer.StatePath);
        if (state == null) return;
        if (state.Phase == PhaseStaged)
        {
            try { Directory.Delete(installer.StagingDir, true); } catch (Exception) { }
            File.Delete(installer.StatePath);
            return;
        }
        if (state.Phase == PhaseApplied)
        {
            bool healthy = false;
            for (int attempt = 0; attempt < 10; attempt++)
            {
                healthy = await (healthProbe ?? installer.DefaultHealthProbe)(DateTime.UtcNow.AddMinutes(-5)).ConfigureAwait(false);
                if (healthy) break;
                await Task.Delay(500).ConfigureAwait(false);
            }
            if (healthy)
            {
                File.Delete(installer.StatePath);
                try { Directory.Delete(state.BackupDir, true); } catch (Exception) { }
            }
            else
            {
                installer.RestoreBackup();
                File.Delete(installer.StatePath);
            }
        }
    }
}
