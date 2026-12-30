using System.Diagnostics;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Xml.Linq;

namespace HapticBridge.Integrations.Apollo;

public enum ApolloAudioMode { Unreachable, Unsupported, Available, Enabled }

public sealed record ApolloNetworkAddress(string Adapter, string Address, int Port)
{
    public string Endpoint => $"{Address}:{Port}";
}

public sealed record ApolloHostIdentity(string Uuid, string CertificatePin);

public sealed record ApolloHostStatus(Uri WebUi, ApolloAudioMode AudioMode, bool IsInstalled)
{
    public string? ConfigurationPath { get; init; }
    public string? CertificatePath { get; init; }
    public string? TrustedInstalledExecutable { get; init; }
    public bool IsRunning { get; init; }
    public bool CanStart { get; init; }
    public bool HasRunningApp { get; init; }
    public IReadOnlyList<string> Addresses { get; init; } = [];
    public string? HotspotAddress { get; init; }
    public IReadOnlyList<ApolloNetworkAddress> NetworkAddresses { get; init; } = [];
    public ApolloNetworkAddress? HotspotNetworkAddress { get; init; }
    public string? HostName { get; init; }
}

public sealed class ApolloHostClient(ApolloIntegration apollo)
{
    private static readonly HttpClient Client = new(new HttpClientHandler
    {
        UseProxy = false,
        AllowAutoRedirect = false
    })
    {
        Timeout = TimeSpan.FromSeconds(2),
        MaxResponseContentBufferSize = 64 * 1024
    };

    /// <summary>Reads the identity of the configured local Apollo host for a pinned association request.</summary>
    public async Task<ApolloHostIdentity?> ReadLocalIdentityAsync(CancellationToken cancellationToken = default)
        => await ReadLocalIdentityAsync(cancellationToken, _ => { }).ConfigureAwait(false);

    public async Task<ApolloHostIdentity?> ReadLocalIdentityAsync(CancellationToken cancellationToken, Action<string> report)
    {
        var identity = await ReadIdentityAttemptAsync(cancellationToken, report).ConfigureAwait(false);
        if (identity != null || cancellationToken.IsCancellationRequested) return identity;
        report("Identity unavailable · retrying once");
        await Task.Delay(200, cancellationToken).ConfigureAwait(false);
        return await ReadIdentityAttemptAsync(cancellationToken, report).ConfigureAwait(false);
    }

    private async Task<ApolloHostIdentity?> ReadIdentityAttemptAsync(CancellationToken cancellationToken, Action<string> report)
    {
        string? runningExecutable = ApolloIntegration.RunningHostExecutable(out _);
        string installedExecutable = ApolloIntegration.InstalledExecutable;
        var source = string.IsNullOrEmpty(runningExecutable) ||
            string.Equals(runningExecutable, installedExecutable, StringComparison.OrdinalIgnoreCase)
            ? apollo : new RunningApolloConfiguration(runningExecutable);
        var config = source.ReadConfiguration();
        string? configDirectory = Path.IsPathFullyQualified(source.ConfigurationPath)
            ? Path.GetDirectoryName(source.ConfigurationPath)
            : Path.IsPathFullyQualified(installedExecutable)
                ? Path.Combine(Path.GetDirectoryName(installedExecutable)!, "config") : null;
        if (configDirectory is null) { report("Configuration directory unavailable"); return null; }
        string? certificatePath = ResolveCertificatePath(configDirectory, config);
        if (certificatePath is null) { report("Invalid certificate path"); return null; }

        var (serverInfo, webUi) = GetLocalEndpoints(config.RawSettings.GetValueOrDefault("port"));
        try
        {
            string response = await Client.GetStringAsync(serverInfo, cancellationToken).ConfigureAwait(false);
            var root = XDocument.Parse(response).Root;
            string? rawUuid = (string?)root?.Element("uniqueid");
            if (root?.Name != "root" || root.Attribute("status_code")?.Value != "200" ||
                !Guid.TryParseExact(rawUuid, "D", out Guid uuid))
            {
                report("Invalid serverinfo identity");
                return null;
            }
            report("Server identity received");

            string pin;
            try
            {
                using var certificate = X509Certificate2.CreateFromPem(await File.ReadAllTextAsync(certificatePath, cancellationToken)
                    .ConfigureAwait(false));
                DateTime now = DateTime.UtcNow;
                if (now < certificate.NotBefore.ToUniversalTime() || now > certificate.NotAfter.ToUniversalTime())
                {
                    report("Certificate outside validity period");
                    return null;
                }
                pin = Convert.ToHexStringLower(certificate.GetCertHash(HashAlgorithmName.SHA256));
            }
            catch (UnauthorizedAccessException)
            {
                report("Certificate access denied · checking installed service owner and TLS");
                var trusted = TrustedInstalledExecutable(installedExecutable, runningExecutable);
                if (trusted is null) return null;
                using var admin = new ApolloAdminClient(new ApolloHostStatus(webUi, ApolloAudioMode.Available, true)
                    { TrustedInstalledExecutable = trusted });
                pin = await admin.ReadVerifiedPinAsync(cancellationToken).ConfigureAwait(false);
            }
            report("Local identity available");
            return new(uuid.ToString("D").ToLowerInvariant(), pin);
        }
        catch (Exception error) when (error is HttpRequestException or OperationCanceledException or IOException or
            UnauthorizedAccessException or System.Xml.XmlException or CryptographicException or ArgumentException)
        {
            report($"Identity read failed · {error.GetType().Name}");
            return null;
        }
    }

    public async Task<ApolloHostStatus> InspectAsync()
    {
        var runningExecutable = ApolloIntegration.RunningHostExecutable(out bool running);
        string installedExecutable = ApolloIntegration.InstalledExecutable;
        var source = string.IsNullOrEmpty(runningExecutable) ||
            string.Equals(runningExecutable, installedExecutable, StringComparison.OrdinalIgnoreCase)
            ? apollo : new RunningApolloConfiguration(runningExecutable);
        var config = source.ReadConfiguration();
        string? configDirectory = Path.IsPathFullyQualified(source.ConfigurationPath)
            ? Path.GetDirectoryName(source.ConfigurationPath)
            : Path.IsPathFullyQualified(installedExecutable)
                ? Path.Combine(Path.GetDirectoryName(installedExecutable)!, "config") : null;
        var (serverInfo, webUi) = GetLocalEndpoints(config.RawSettings.GetValueOrDefault("port"));
        var (lanAddresses, hotspotAddress) = ReadAddresses(serverInfo.Port);
        bool installed = apollo.IsInstalled;
        var status = new ApolloHostStatus(webUi, ApolloAudioMode.Unreachable, installed)
        {
            IsRunning = running,
            ConfigurationPath = configDirectory is null ? null :
                Path.IsPathFullyQualified(source.ConfigurationPath) ? source.ConfigurationPath : Path.Combine(configDirectory, "sunshine.conf"),
            CertificatePath = configDirectory is null ? null : ResolveCertificatePath(configDirectory, config),
            TrustedInstalledExecutable = TrustedInstalledExecutable(installedExecutable, runningExecutable),
            CanStart = Path.IsPathFullyQualified(installedExecutable) && File.Exists(installedExecutable),
            Addresses = lanAddresses.Select(address => FormatLanAddress(IPAddress.Parse(address.Address), address.Port)).ToArray(),
            HotspotAddress = hotspotAddress is null ? null : FormatLanAddress(IPAddress.Parse(hotspotAddress.Address), hotspotAddress.Port),
            NetworkAddresses = lanAddresses,
            HotspotNetworkAddress = hotspotAddress
        };
        try
        {
            string response = await Client.GetStringAsync(serverInfo).ConfigureAwait(false);
            var root = XDocument.Parse(response).Root;
            var mode = ReadAudioMode(root);
            return status with
            {
                AudioMode = mode,
                IsRunning = running || mode != ApolloAudioMode.Unreachable,
                HasRunningApp = string.Equals((string?)root?.Element("state"), "SUNSHINE_SERVER_BUSY",
                    StringComparison.OrdinalIgnoreCase) ||
                    (int.TryParse((string?)root?.Element("currentgame"), out int game) && game != 0),
                HostName = mode == ApolloAudioMode.Unreachable ? null : (string?)root?.Element("hostname")
            };
        }
        catch (Exception exception) when (exception is HttpRequestException or OperationCanceledException or System.Xml.XmlException)
        {
            return status;
        }
    }

    private static string? TrustedInstalledExecutable(string installed, string? running)
    {
        string programFiles = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles);
        if (string.IsNullOrEmpty(programFiles)) return null;
        string expected = Path.Combine(programFiles, "Apollo", "sunshine.exe");
        return string.Equals(expected, installed, StringComparison.OrdinalIgnoreCase) &&
            (running is null || string.Equals(expected, running, StringComparison.OrdinalIgnoreCase))
            ? expected : null;
    }

    public void StartInstalledHost()
    {
        ApolloIntegration.RunningHostExecutable(out bool running);
        if (running) return;
        string executable = ApolloIntegration.InstalledExecutable;
        if (!Path.IsPathFullyQualified(executable) || !File.Exists(executable))
            throw new FileNotFoundException("Apollo was not found. Install it from Check PC setup.");
        using var process = Process.Start(ApolloIntegration.CreateStartInfo());
        if (process is null) throw new InvalidOperationException("Windows did not start Apollo.");
        if (!process.WaitForExit(15000)) return;
        if (process.ExitCode != 0 && process.ExitCode != 1056)
            throw new InvalidOperationException("Windows could not start Apollo’s service. Check that Apollo is installed and its service is enabled.");
    }

    public async Task<(string Address, string Ssid, string Password, int Security)?> PrepareDirectAsync(CancellationToken token)
    {
        await StartMobileHotspotAsync().WaitAsync(token);
        for (int i = 0; i < 12; i++)
        {
            var address = WindowsMobileHotspot.FindAddress(System.Net.NetworkInformation.NetworkInterface.GetAllNetworkInterfaces());
            if (address != null)
            {
                var config = await WindowsMobileHotspot.ReadConfigurationAsync().WaitAsync(token);
                return config.Security is 2 or 3 ? (address.ToString(), config.NetworkName, config.Password, config.Security) : null;
            }
            await Task.Delay(500, token);
        }
        return null;
    }

    public Task StartMobileHotspotAsync() => WindowsMobileHotspot.StartAsync();
    public bool HasMobileHotspotAddress() => WindowsMobileHotspot.FindAddress(
        System.Net.NetworkInformation.NetworkInterface.GetAllNetworkInterfaces()) is not null;
    public Task<(string NetworkName, string Password)> ReadMobileHotspotCredentialsAsync() => WindowsMobileHotspot.ReadCredentialsAsync();

    private static string? ResolveCertificatePath(string directory, ApolloConfigModel config)
    {
        try
        {
            var configured = config.RawSettings.GetValueOrDefault("cert");
            return Path.GetFullPath(string.IsNullOrWhiteSpace(configured)
                ? Path.Combine("credentials", "cacert.pem") : configured, directory);
        }
        catch (ArgumentException) { return null; }
    }

    private sealed class RunningApolloConfiguration(string executable) : ApolloIntegration
    {
        public override string ConfigurationPath => Path.Combine(Path.GetDirectoryName(executable)!, "config", "sunshine.conf");
    }

    private static (IReadOnlyList<ApolloNetworkAddress> Lan, ApolloNetworkAddress? Hotspot) ReadAddresses(int port)
    {
        try
        {
            var interfaces = NetworkInterface.GetAllNetworkInterfaces();
            var hotspot = WindowsMobileHotspot.FindAddress(interfaces);
            var adapters = interfaces
                .Where(adapter => adapter.OperationalStatus == OperationalStatus.Up &&
                    adapter.NetworkInterfaceType is NetworkInterfaceType.Wireless80211 or NetworkInterfaceType.Ethernet)
                .Where(adapter => !WindowsMobileHotspot.IsHotspotAdapter(adapter))
                .Select(adapter => (adapter.Name, Ip: adapter.GetIPProperties()))
                .ToArray();
            var routed = adapters.Where(adapter => adapter.Ip.GatewayAddresses.Any(gateway =>
                gateway.Address.AddressFamily == AddressFamily.InterNetwork && !gateway.Address.Equals(IPAddress.Any))).ToArray();
            var lan = (routed.Length > 0 ? routed : adapters)
                .SelectMany(adapter => adapter.Ip.UnicastAddresses
                    .Select(address => (adapter.Name, address.Address)))
                .Where(entry => entry.Address.AddressFamily == AddressFamily.InterNetwork &&
                    !IPAddress.IsLoopback(entry.Address) && !entry.Address.Equals(IPAddress.Any) &&
                    !entry.Address.ToString().StartsWith("169.254.", StringComparison.Ordinal))
                .DistinctBy(entry => entry.Address)
                .Select(entry => new ApolloNetworkAddress(entry.Name, entry.Address.ToString(), port))
                .ToArray();
            return (lan, hotspot is null ? null : new ApolloNetworkAddress("PC hotspot", hotspot.ToString(), port));
        }
        catch (NetworkInformationException) { return ([], null); }
    }

    internal static string FormatLanAddress(IPAddress address, int port) =>
        port == 47989 ? address.ToString() : new IPEndPoint(address, port).ToString();

    internal static (Uri ServerInfo, Uri WebUi) GetLocalEndpoints(string? savedPort)
    {
        const int defaultPort = 47989;
        int port = int.TryParse(savedPort, out int configured) && configured is >= 1019 and <= 65514
            ? configured : defaultPort;
        return (new Uri($"http://127.0.0.1:{port}/serverinfo"), new Uri($"https://localhost:{port + 1}/"));
    }

    internal static ApolloAudioMode ReadAudioMode(string serverInfo) => ReadAudioMode(XDocument.Parse(serverInfo).Root);

    private static ApolloAudioMode ReadAudioMode(XElement? root)
    {
        if (root?.Name != "root" || root.Attribute("status_code")?.Value != "200" || root.Element("PairStatus") is null)
            return ApolloAudioMode.Unreachable;

        return (string?)root.Element("HapticBridgeRemoteInputAudio") switch
        {
            "enabled" => ApolloAudioMode.Enabled,
            "disabled" => ApolloAudioMode.Available,
            _ => ApolloAudioMode.Unsupported
        };
    }
}
