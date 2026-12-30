using System.Diagnostics;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;

namespace HapticBridge.Integrations.Apollo;

/// <summary>Starts Windows Mobile hotspot with the user's existing network name and password.</summary>
internal static class WindowsMobileHotspot
{
    // Windows PowerShell projects the built-in WinRT API without an added desktop runtime dependency.
    // These fixed scripts accept no user input. Credentials are read for manual reveal or a paired direct network request.
    private const string ManagerScript = """
        $ErrorActionPreference = 'Stop'
        [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
        $network = [Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,ContentType=WindowsRuntime]
        $tethering = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager,Windows.Networking.NetworkOperators,ContentType=WindowsRuntime]

        $profiles = @($network::GetInternetConnectionProfile())
        $profiles += @($network::GetConnectionProfiles() | Where-Object {
            ($_.IsWlanConnectionProfile -or $_.NetworkAdapter.IanaInterfaceType -eq 6) -and
                $_.GetNetworkConnectivityLevel() -ne 'None'
        })
        $profiles = @($profiles | Where-Object { $null -ne $_ })
        if ($profiles.Count -eq 0) { 'NoConnection'; exit }
        $profile = $profiles | Where-Object {
            $tethering::GetTetheringCapabilityFromConnectionProfile($_) -eq 'Enabled'
        } | Select-Object -First 1
        if ($null -eq $profile) { 'Unavailable'; exit }

        $manager = $tethering::CreateFromConnectionProfile($profile)
        """;

    private const string StartScript = ManagerScript + "\n" + """
        if ($manager.TetheringOperationalState -eq 'On') { 'Success'; exit }
        Add-Type -AssemblyName System.Runtime.WindowsRuntime
        $result = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringOperationResult,Windows.Networking.NetworkOperators,ContentType=WindowsRuntime]
        $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
            $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and
                $_.GetParameters().Count -eq 1 -and
                $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
        } | Select-Object -First 1
        $task = $asTask.MakeGenericMethod($result).Invoke($null, @($manager.StartTetheringAsync()))
        if (!$task.Wait(12000)) { 'TimedOut'; exit }
        $task.Result.Status.ToString()
        """;

    private const string CredentialsScript = ManagerScript + "\n" + """
        if ($manager.TetheringOperationalState -ne 'On') { exit 1 }
        $configuration = $manager.GetCurrentAccessPointConfiguration()
        $kind = [string]$configuration.AuthenticationKind
        if ($kind -eq 'Wpa3') { $security = 3 }
        elseif (!$kind -or $kind -eq 'Wpa2' -or $kind -eq 'Wpa3TransitionMode') { $security = 2 }
        else { $security = 0 }
        @{ networkName = $configuration.Ssid; password = $configuration.Passphrase; security = $security } | ConvertTo-Json -Compress
        """;

    internal static bool IsHotspotAdapter(NetworkInterface adapter) =>
        adapter.Description.StartsWith("Microsoft Wi-Fi Direct Virtual Adapter", StringComparison.OrdinalIgnoreCase);

    internal static IPAddress? FindAddress(IEnumerable<NetworkInterface> adapters)
    {
        var addresses = adapters
            .Where(adapter => adapter.OperationalStatus == OperationalStatus.Up && IsHotspotAdapter(adapter))
            .SelectMany(adapter => adapter.GetIPProperties().UnicastAddresses)
            .Select(address => address.Address)
            .Where(IsPrivateIPv4)
            .Distinct()
            .Take(2)
            .ToArray();
        return addresses is [var address] ? address : null;
    }

    private static bool IsPrivateIPv4(IPAddress address)
    {
        if (address.AddressFamily != AddressFamily.InterNetwork) return false;
        byte[] parts = address.GetAddressBytes();
        return parts[0] == 10 || (parts[0] == 172 && parts[1] is >= 16 and <= 31) ||
            (parts[0] == 192 && parts[1] == 168);
    }

    // A startup preference, authenticated direct offer, and manual retry
    // can overlap. Serialize WinRT start operations (never on audio threads).
    private static readonly SemaphoreSlim StartGate = new(1, 1);
    internal static async Task StartAsync()
    {
        await StartGate.WaitAsync().ConfigureAwait(false);
        try { await StartCoreAsync().ConfigureAwait(false); }
        finally { StartGate.Release(); }
    }
    private static async Task StartCoreAsync()
    {
        var (exitCode, output, error) = await RunAsync(StartScript).ConfigureAwait(false);
        if (exitCode == 0 && output == "Success") return;

        Trace.TraceWarning("Windows Mobile hotspot could not start. Exit {0}, status {1}, detail {2}.",
            exitCode, output, error);
        throw new InvalidOperationException(output switch
        {
            "NoConnection" => "Windows needs a connected Wi-Fi or Ethernet network to start its hotspot.",
            "WiFiDeviceOff" => "Turn on Wi-Fi in Windows, then try again.",
            "TimedOut" or "OperationInProgress" => "Windows is still setting up the hotspot. Wait a few seconds, then select Refresh.",
            _ => "Windows couldn’t start the hotspot. Open Hotspot settings to check availability, or select Home Wi-Fi / Ethernet."
        });
    }

    internal static async Task<(string NetworkName, string Password)> ReadCredentialsAsync()
    {
        var result = await ReadConfigurationAsync();
        return (result.NetworkName, result.Password);
    }

    internal static async Task<(string NetworkName, string Password, int Security)> ReadConfigurationAsync()
    {
        var (exitCode, output, _) = await RunAsync(CredentialsScript).ConfigureAwait(false);
        if (exitCode == 0 && output.StartsWith('{'))
        {
            try
            {
                using var document = JsonDocument.Parse(output);
                if (document.RootElement.TryGetProperty("networkName", out var name) &&
                    document.RootElement.TryGetProperty("password", out var password) &&
                    name.ValueKind == JsonValueKind.String && password.ValueKind == JsonValueKind.String &&
                    name.GetString() is { Length: > 0 } networkName &&
                    password.GetString() is { Length: > 0 } passphrase)
                    return (networkName, passphrase, document.RootElement.GetProperty("security").GetInt32());
            }
            catch (JsonException)
            {
                // The output contains a credential. Never include it in errors or traces.
            }
        }
        throw new InvalidOperationException("Open Hotspot settings to check the network name and password.");
    }

    private static async Task<(int ExitCode, string Output, string Error)> RunAsync(string script)
    {
        var info = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory,
            "WindowsPowerShell", "v1.0", "powershell.exe"))
        {
            UseShellExecute = false,
            CreateNoWindow = true,
            WorkingDirectory = Environment.SystemDirectory,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8
        };
        string encodedScript = Convert.ToBase64String(Encoding.Unicode.GetBytes(script));
        foreach (string argument in new[] { "-NoProfile", "-NonInteractive", "-EncodedCommand", encodedScript })
            info.ArgumentList.Add(argument);

        using var process = Process.Start(info) ??
            throw new InvalidOperationException("Windows could not open the hotspot service.");
        var stdout = process.StandardOutput.ReadToEndAsync();
        var stderr = process.StandardError.ReadToEndAsync();
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(18));
        try { await process.WaitForExitAsync(timeout.Token).ConfigureAwait(false); }
        catch (OperationCanceledException)
        {
            if (!process.HasExited) process.Kill();
            throw new InvalidOperationException("Windows took too long to respond. Check Hotspot settings.");
        }

        var output = (await stdout.ConfigureAwait(false)).Trim();
        var error = await stderr.ConfigureAwait(false);
        return (process.ExitCode, output, error);
    }
}
