using System.IO;
using System.Windows.Input;
using HapticBridge.Setup.Updates;

namespace HapticBridge.UI.ViewModels;

/// <summary>Compact Updates section state: current version, channel, latest offer, checks and download progress.</summary>
public class UpdatesViewModel : ViewModelBase
{
    private readonly SelfUpdateService _service;
    private UpdateVersion? _installed;
    private int _channel;
    private UpdateRelease? _latest;
    private string _lastCheckText = "Never";
    private string _statusText = string.Empty;
    private string _releaseNotes = string.Empty;
    private bool _isChecking;
    private bool _isDownloading;
    private double _progressPercent;
    private bool _hasUpdate;

    public UpdatesViewModel(SelfUpdateService service, UpdateVersion? installed)
    {
        _service = service;
        _installed = installed;
        _channel = service.Settings.Channel(installed);
        RefreshCheckText();
        CheckCommand = Track(new AsyncRelayCommand(CheckNowAsync, () => !_isChecking && !_isDownloading));
        CancelCommand = Track(new RelayCommand(CancelDownload, () => _isDownloading));
        InstallCommand = Track(new RelayCommand(() => RequestInstallApproval?.Invoke(_latest!), () => HasUpdate && !_isDownloading));
        DismissCommand = Track(new RelayCommand(DismissOffer, () => HasUpdate && !_isDownloading));
        SetChannelCommand = Track(new RelayCommand<object?>(parameter => SetChannel(
            parameter is int value ? value : int.TryParse(parameter?.ToString(), out int parsed) ? parsed : _channel)));
    }

    public string CurrentVersion => _installed?.ToString() ?? _service.CurrentVersion;
    public string ChannelName => _channel == UpdateSettings.ChannelPrerelease ? "Stable + Pre-release" : "Stable";
    public bool IsStableChannel => _channel == UpdateSettings.ChannelStable;
    public bool IsPrereleaseChannel => _channel == UpdateSettings.ChannelPrerelease;

    public bool HasUpdate
    {
        get => _hasUpdate;
        private set => SetProperty(ref _hasUpdate, value);
    }

    public string LatestText => _latest == null ? "Up to date" : _latest.Title.Length > 0 ? _latest.Title : _latest.Tag;
    public string LatestTag => _latest?.Tag ?? string.Empty;
    public string LatestUrl => _latest?.HtmlUrl ?? string.Empty;
    public string LastCheckText
    {
        get => _lastCheckText;
        private set => SetProperty(ref _lastCheckText, value);
    }

    public string StatusText
    {
        get => _statusText;
        private set => SetProperty(ref _statusText, value);
    }

    public string ReleaseNotes
    {
        get => _releaseNotes;
        private set => SetProperty(ref _releaseNotes, value);
    }

    public bool IsChecking
    {
        get => _isChecking;
        private set => SetProperty(ref _isChecking, value);
    }

    public bool IsDownloading
    {
        get => _isDownloading;
        private set
        {
            if (SetProperty(ref _isDownloading, value)) RefreshCommands();
        }
    }

    public double ProgressPercent
    {
        get => _progressPercent;
        private set => SetProperty(ref _progressPercent, value);
    }

    public ICommand CheckCommand { get; }
    public ICommand CancelCommand { get; }
    public ICommand InstallCommand { get; }
    public ICommand DismissCommand { get; }
    public ICommand SetChannelCommand { get; }

    /// <summary>Raised after the user approves the confirmation dialog; the app then downloads, stages and hands off.</summary>
    public event Action<UpdateRelease>? RequestInstallApproval;

    /// <summary>Startup auto-check: skipped when not due, deferred while a controller session owns the device.</summary>
    public async Task RunStartupCheckAsync(Func<bool> busyProvider, TimeSpan? retryDelay = null)
    {
        if (!_service.Settings.CheckDue(DateTime.UtcNow)) return;
        TimeSpan delay = retryDelay ?? TimeSpan.FromSeconds(60);
        for (int attempt = 0; attempt < 5 && busyProvider(); attempt++)
            await Task.Delay(delay);
        await CheckCoreAsync(manual: false);
    }

    public async Task CheckNowAsync() => await CheckCoreAsync(manual: true);

    private async Task CheckCoreAsync(bool manual)
    {
        IsChecking = true;
        StatusText = manual ? "Checking for updates…" : "Checking for updates in the background…";
        try
        {
            List<UpdateRelease> releases = await _service.CheckAsync();
            UpdateRelease? offer = _service.SelectOffer(releases, _installed);
            _latest = offer;
            HasUpdate = offer != null;
            ReleaseNotes = offer?.Body ?? string.Empty;
            StatusText = offer == null ? "No newer version on this channel." : "A newer version is available.";
        }
        catch (UpdateCheckException exception)
        {
            // A failed check never offers an update and never clears a valid previous offer.
            StatusText = exception.Message;
            _service.Settings.SetLastResult(exception.Message);
        }
        catch (OperationCanceledException)
        {
            StatusText = "Update check was cancelled.";
        }
        finally
        {
            IsChecking = false;
            RefreshCheckText();
            RefreshOfferText();
            RefreshCommands();
        }
    }

    public void SetChannel(int channel)
    {
        if (channel == _channel) return;
        _channel = channel == UpdateSettings.ChannelPrerelease ? UpdateSettings.ChannelPrerelease : UpdateSettings.ChannelStable;
        _service.Settings.SetChannel(_channel);
        OnPropertyChanged(nameof(ChannelName));
        OnPropertyChanged(nameof(IsStableChannel));
        OnPropertyChanged(nameof(IsPrereleaseChannel));
        _ = CheckCoreAsync(manual: true);
    }

    public void DismissOffer()
    {
        if (_latest == null) return;
        _service.DismissCurrent(_latest.Tag);
        HasUpdate = false;
        _latest = null;
        StatusText = "Update dismissed.";
        RefreshOfferText();
        RefreshCommands();
    }

    internal void ReportLaunchFailure(string reason) =>
        StatusText = "Update did not start. Retry or use the Windows installer. " + reason;

    public void CancelDownload() => _service.CancelDownload();

    /// <summary>Downloads and stages the approved offer. The caller launches the external installer afterwards.</summary>
    public async Task<bool> DownloadAndStageAsync()
    {
        if (_latest == null) return false;
        IsDownloading = true;
        ProgressPercent = 0;
        StatusText = "Downloading " + _latest.Tag + "…";
        try
        {
            await _service.StageAsync(_latest, new Progress<double>(percent => ProgressPercent = percent * 100));
            StatusText = "Package verified. Ready to install.";
            ProgressPercent = 100;
            return true;
        }
        catch (OperationCanceledException)
        {
            StatusText = "Download cancelled.";
            return false;
        }
        catch (UpdateCheckException exception)
        {
            StatusText = exception.Message;
            return false;
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or InvalidDataException or System.Net.Http.HttpRequestException or System.Security.Cryptography.CryptographicException)
        {
            StatusText = "The package could not be prepared: " + exception.Message;
            return false;
        }
        finally
        {
            IsDownloading = false;
            RefreshCommands();
        }
    }

    private void RefreshCheckText()
    {
        long last = _service.Settings.LastCheck();
        LastCheckText = last == 0 ? "Never" : DateTimeOffset.FromUnixTimeSeconds(last).LocalDateTime.ToString("yyyy-MM-dd HH:mm");
    }

    private void RefreshOfferText()
    {
        OnPropertyChanged(nameof(LatestText));
        OnPropertyChanged(nameof(LatestTag));
        OnPropertyChanged(nameof(LatestUrl));
    }
}
