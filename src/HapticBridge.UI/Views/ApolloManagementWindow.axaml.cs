using System.IO;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text.Json;
using HapticBridge.Integrations.Apollo;
using HapticBridge.Setup.Backups;
using HapticBridge.UI.ViewModels;

namespace HapticBridge.UI.Views;

public partial class ApolloManagementWindow : UserControl
{
    private readonly ApolloAdminClient _client;
    private readonly ApolloHostStatus _host;
    private readonly ApolloManagementPage _page;
    private readonly Func<Task<bool>> _waitForStop;
    private bool _busy;

    internal bool Busy => _busy;
    private Window OwnerWindow => (Window)TopLevel.GetTopLevel(this)!;
    private void Close() => OwnerWindow.Close();
    private void Dismiss(object? sender, RoutedEventArgs args) => Close();

    public ApolloManagementWindow(ApolloAdminClient client, ApolloHostStatus host, ApolloManagementPage page,
        Func<Task<bool>> waitForStop)
    {
        _client = client;
        _host = host;
        _page = page;
        _waitForStop = waitForStop;
        InitializeComponent();
        Heading.Text = page switch
        {
            ApolloManagementPage.Audio => "Controller + Audio",
            ApolloManagementPage.Stop => "Stop Apollo",
            _ => "Pair or manage devices"
        };
        Loaded += OnLoaded;
        CloseButton.IsVisible = Heading.IsVisible = page != ApolloManagementPage.Devices;
        DevicesPanel.IsVisible = page == ApolloManagementPage.Devices;
    }

    internal Control DetachAccount()
    {
        ContentPanel.Children.Remove(SignInPanel);
        return SignInPanel;
    }

    private async void OnLoaded(object? sender, RoutedEventArgs args)
    {
        Loaded -= OnLoaded;
        await RunAsync("Checking Apollo sign-in…", LoadPageAsync, offerSignIn: true);
    }

    private async Task LoadPageAsync()
    {
        var devices = await _client.ReadDevicesAsync();
        SignInPanel.IsVisible = false;
        switch (_page)
        {
            case ApolloManagementPage.Devices:
                DevicesPanel.IsVisible = true;
                DevicesPanel.IsEnabled = true;
                ShowDevices(devices);
                break;
            case ApolloManagementPage.Audio:
                if (_host.ConfigurationPath is not string path)
                    throw new IOException("The running Apollo host’s configuration file could not be located.");
                var config = await Task.Run(() => ApolloIntegration.ReadHostConfiguration(path));
                if (!config.IsReadable)
                    throw new IOException("Windows could not read the running Apollo host’s configuration file.");
                ControllerAudio.IsChecked = config.IsEnabled("remote_input_audio");
                SeparateGrips.IsChecked = config.IsEnabled("remote_input_haptics");
                SeparateGrips.IsEnabled = ControllerAudio.IsChecked == true;
                AudioPanel.IsVisible = true;
                break;
            case ApolloManagementPage.Stop:
                StopPanel.IsVisible = true;
                break;
        }
    }

    private async void SignIn_Click(object? sender, RoutedEventArgs args)
    {
        string username = Username.Text?.Trim() ?? "";
        string password = Password.Text ?? "";
        if (username.Length == 0 || password.Length == 0)
        {
            Notice.Text = "Enter your Apollo username and password.";
            Notice.Foreground = this.FindResource("ErrorBrush") as Brush ?? Avalonia.Media.Brushes.Gray;
            if (username.Length == 0) Username.Focus();
            else Password.Focus();
            return;
        }

        Password.Text = "";
        await RunAsync("Signing in…", async () =>
        {
            await _client.SignInAsync(username, password);
            await LoadPageAsync();
        });
    }

    private async void Pair_Click(object? sender, RoutedEventArgs args)
    {
        await RunAsync("Sending PIN…", async () =>
        {
            string name = DeviceName.Text?.Trim() ?? "";
            string code = Pin.Text?.Trim() ?? "";
            Pin.Clear();
            bool enabled = await _client.PairForStreamingAsync(code, name.Length == 0 ? "Artemis" : name);
            ShowDevices(await _client.ReadDevicesAsync());
            Notice.Text = enabled ? "Phone paired · Launch Apps enabled." :
                "PIN accepted. Refresh the device list. If paired, check Launch Apps for this phone in Apollo.";
        });
    }

    private async void Refresh_Click(object? sender, RoutedEventArgs args) =>
        await RunAsync("Checking devices…", async () => ShowDevices(await _client.ReadDevicesAsync()));

    private async void Disconnect_Click(object? sender, RoutedEventArgs args)
    {
        if (DeviceList.SelectedItem is not ApolloPairedDevice { Connected: true } device ||
            !await NoticeWindow.Confirm(OwnerWindow, "Disconnect device", $"End the stream for {device.Name}? The device will stay paired.", "Disconnect")) return;
        await RunAsync("Disconnecting device…", async () =>
        {
            await _client.DisconnectAsync(device.Id);
            ShowDevices(await _client.ReadDevicesAsync());
        });
    }

    private async void Forget_Click(object? sender, RoutedEventArgs args)
    {
        if (DeviceList.SelectedItem is not ApolloPairedDevice device ||
            !await NoticeWindow.Confirm(OwnerWindow, "Forget device", $"Forget {device.Name}? You’ll need to pair it again to stream.", "Forget device")) return;
        await RunAsync("Removing pairing…", async () =>
        {
            await _client.ForgetAsync(device.Id);
            var devices = await _client.ReadDevicesAsync();
            ShowDevices(devices);
            Notice.Text = devices.Any(item => item.Id == device.Id)
                ? "Apollo still lists this device. Refresh to check again."
                : "Device removed.";
        });
    }

    private async void SaveAudio_Click(object? sender, RoutedEventArgs args)
    {
        if (_host.ConfigurationPath is not string path) return;
        bool enabled = ControllerAudio.IsChecked == true;
        bool separate = SeparateGrips.IsChecked == true;
        await RunAsync("Saving Apollo settings…", async () =>
        {
            await Task.Run(() => ApolloIntegration.SaveControllerAudio(path, enabled, separate,
                source => new ConfigurationBackupService().CreateBackup("Apollo", source)));
            Notice.Text = "Settings saved. Stop and start Apollo between streams to apply them.";
        });
    }

    private async void Stop_Click(object? sender, RoutedEventArgs args)
    {
        bool stopped = false;
        await RunAsync("Stopping Apollo…", async () =>
        {
            await _client.StopAsync();
            stopped = await _waitForStop();
            if (!stopped) Notice.Text = "Apollo still appears to be running. Refresh its status before trying again.";
        });
        if (stopped) Close();
    }

    private void ShowDevices(IReadOnlyList<ApolloPairedDevice> devices)
    {
        string? selected = (DeviceList.SelectedItem as ApolloPairedDevice)?.Id;
        DeviceList.ItemsSource = devices;
        DeviceList.SelectedItem = devices.FirstOrDefault(device => device.Id == selected);
        DeviceCount.Text = devices.Count == 0 ? "No devices paired." : $"{devices.Count} paired · {devices.Count(device => device.Connected)} connected";
        UpdateDeviceActions();
    }

    private void UpdateDeviceActions()
    {
        var device = DeviceList.SelectedItem as ApolloPairedDevice;
        DisconnectButton.IsEnabled = device?.Connected == true;
        ForgetButton.IsEnabled = device is not null;
    }

    private void DeviceList_SelectionChanged(object? sender, SelectionChangedEventArgs args) => UpdateDeviceActions();

    private void ControllerAudio_Changed(object? sender, RoutedEventArgs args) =>
        SeparateGrips.IsEnabled = ControllerAudio.IsChecked == true;

    private async Task RunAsync(string progress, Func<Task> action, bool offerSignIn = false)
    {
        if (_busy) return;
        _busy = true;
        SignInPanel.IsEnabled = ContentPanel.IsEnabled = false;
        Notice.Foreground = this.FindResource("TextSecondaryBrush") as Brush ?? Avalonia.Media.Brushes.Gray;
        Notice.Text = progress;
        try
        {
            await action();
            if (Notice.Text == progress) Notice.Text = string.Empty;
        }
        catch (ApolloAuthenticationException exception)
        {
            DevicesPanel.IsVisible = _page == ApolloManagementPage.Devices;
            DevicesPanel.IsEnabled = AudioPanel.IsVisible = StopPanel.IsVisible = false;
            Pin.Clear();
            SignInPanel.IsVisible = exception.RequiresSetup ? false : true;
            Notice.Text = offerSignIn && !exception.RequiresSetup ? "Sign in to continue. For a new Apollo account, choose Open Apollo web UI on the dashboard first."
                : exception.Message;
            if (!offerSignIn || exception.RequiresSetup) Notice.Foreground = this.FindResource("ErrorBrush") as Brush ?? Avalonia.Media.Brushes.Gray;
        }
        catch (HttpRequestException exception)
        {
            Notice.Foreground = this.FindResource("ErrorBrush") as Brush ?? Avalonia.Media.Brushes.Gray;
            Notice.Text = exception.InnerException is IOException peerError &&
                exception.HttpRequestError == HttpRequestError.ConnectionError
                ? peerError.Message
                : exception.HttpRequestError == HttpRequestError.SecureConnectionError
                    ? "Apollo’s local HTTPS certificate or TLS handshake could not be verified. Reopen this window to retry."
                    : "Apollo’s local web service did not respond. Check that Apollo is running, then retry.";
        }
        catch (ObjectDisposedException) { /* Remote play was closed during the request. */ }
        catch (OperationCanceledException)
        {
            Notice.Foreground = this.FindResource("ErrorBrush") as Brush ?? Avalonia.Media.Brushes.Gray;
            Notice.Text = "Apollo took too long to respond. Check the current status and try again.";
        }
        catch (JsonException)
        {
            Notice.Foreground = this.FindResource("ErrorBrush") as Brush ?? Avalonia.Media.Brushes.Gray;
            Notice.Text = "Apollo returned an unexpected response.";
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or
            InvalidOperationException or ArgumentException or CryptographicException)
        {
            Notice.Foreground = this.FindResource("ErrorBrush") as Brush ?? Avalonia.Media.Brushes.Gray;
            Notice.Text = exception.Message;
        }
        finally
        {
            SignInPanel.IsEnabled = ContentPanel.IsEnabled = true;
            _busy = false;
        }
    }
}
