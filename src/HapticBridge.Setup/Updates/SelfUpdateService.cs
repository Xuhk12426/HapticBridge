using System.Diagnostics;

namespace HapticBridge.Setup.Updates;

/// <summary>Coordinates checking, downloading, staging and handing off to the external installer.</summary>
public sealed class SelfUpdateService
{
    public const string ApplyCommand = "--apply-self-update";

    private readonly UpdateChecker _checker;
    private readonly UpdateDownloader _downloader;
    private CancellationTokenSource? _downloadCancellation;

    public string CurrentVersion { get; }
    public UpdateSettings Settings { get; }
    public UpdateInstaller Installer { get; }

    public SelfUpdateService(string currentVersion, UpdateSettings settings,
        UpdateChecker? checker = null, UpdateDownloader? downloader = null,
        string? installDir = null, string? updateRoot = null)
    {
        CurrentVersion = currentVersion;
        Settings = settings;
        _checker = checker ?? new UpdateChecker();
        _downloader = downloader ?? new UpdateDownloader();
        Installer = new UpdateInstaller(
            installDir ?? AppContext.BaseDirectory.TrimEnd('\\', '/'),
            updateRoot ?? DefaultUpdateRoot);
    }

    public static string DefaultUpdateRoot =>
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "HapticBridge", "Updates");

    public string UserAgent => "HapticBridge/" + CurrentVersion;

    /// <summary>Selects the newest applicable offer, honoring the channel and any dismissal.</summary>
    public UpdateRelease? SelectOffer(IReadOnlyList<UpdateRelease> releases, UpdateVersion? installed)
    {
        UpdateRelease? release = UpdatePolicy.Pick(releases, installed, Settings.Channel(installed) == UpdateSettings.ChannelPrerelease);
        if (release == null) return null;
        if (Settings.Dismissed() == release.Tag) return null;
        return release;
    }

    /// <summary>Runs a feed check. Network failures raise <see cref="UpdateCheckException"/> and never yield an offer.</summary>
    public async Task<List<UpdateRelease>> CheckAsync(CancellationToken cancellationToken = default)
    {
        try
        {
            return await _checker.CheckAsync(UserAgent, cancellationToken).ConfigureAwait(false);
        }
        finally
        {
            Settings.SetLastCheck(DateTime.UtcNow);
        }
    }

    public void DismissCurrent(string tag) => Settings.Dismiss(tag);

    /// <summary>Downloads, verifies, safely extracts and validates the package, leaving a staged transaction.</summary>
    public async Task<UpdateRelease.Asset> StageAsync(UpdateRelease release, IProgress<double>? progress = null,
        CancellationToken cancellationToken = default)
    {
        UpdateRelease.Asset? asset = release.PickWindowsAsset();
        if (asset == null)
            throw new UpdateCheckException("This release does not publish a Windows x64 package.");
        if (!Installer.TryAcquireLock())
            throw new UpdateCheckException("Another update is already in progress.");
        _downloadCancellation = new CancellationTokenSource();
        CancellationToken linked = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken, _downloadCancellation.Token).Token;
        try
        {
            string destination = Path.Combine(Installer.UpdateRoot, "downloads", asset.Name);
            IProgress<long>? bytes = progress == null ? null : new Progress<long>(received =>
                progress.Report(asset.Size <= 0 ? 0 : Math.Min(1.0, (double)received / asset.Size)));
            await _downloader.DownloadAsync(asset, destination, bytes, linked).ConfigureAwait(false);
            if (Directory.Exists(Installer.StagingDir))
            {
                if ((File.GetAttributes(Installer.StagingDir) & FileAttributes.ReparsePoint) != 0)
                    throw new UpdateCheckException("The update staging directory is a reparse point.");
                Directory.Delete(Installer.StagingDir, true);
            }
            Directory.CreateDirectory(Installer.StagingDir);
            UpdateInstaller.SafeExtract(destination, Installer.StagingDir);
            (bool ok, string reason) = UpdateInstaller.ValidatePackage(Installer.StagingDir);
            if (!ok) throw new UpdateCheckException(reason);
            Installer.WriteState(UpdateInstaller.PhaseStaged, release.Tag);
            return asset;
        }
        catch
        {
            Installer.ReleaseLock();
            throw;
        }
        finally
        {
            _downloadCancellation?.Dispose();
            _downloadCancellation = null;
        }
    }

    public void CancelDownload() => _downloadCancellation?.Cancel();

    public bool RequiresElevation() => !Installer.InstallDirWritable();

    /// <summary>Launches the external updater and signals the caller to exit. Returns the updater process id.</summary>
    public int LaunchInstaller()
    {
        string executable = Path.Combine(AppContext.BaseDirectory, "HapticBridge.exe");
        ProcessStartInfo start = new ProcessStartInfo(executable, ApplyCommand)
        {
            UseShellExecute = false,
            WorkingDirectory = Path.GetDirectoryName(executable)!,
        };
        using Process process = Process.Start(start)!;
        return process.Id;
    }

    /// <summary>Writes the heartbeat the external updater's health probe reads.</summary>
    public static void WriteHeartbeat(string updateRoot)
    {
        try
        {
            Directory.CreateDirectory(updateRoot);
            File.WriteAllText(Path.Combine(updateRoot, UpdateInstaller.HeartbeatName),
                System.Text.Json.JsonSerializer.Serialize(new { pid = Environment.ProcessId, utc = DateTimeOffset.UtcNow.ToUnixTimeSeconds(), utcTicks = DateTime.UtcNow.Ticks }));
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }
}
