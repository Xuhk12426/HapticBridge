using System.Net;
using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text.Json;

namespace HapticBridge.Integrations.Apollo;

public sealed record ApolloPairedDevice(string Id, string Name, bool Connected)
{
    public string Label => $"{Name} · {(Connected ? "Connected" : "Paired, offline")}";
}

/// <summary>One authenticated session with a certificate-pinned local Apollo host.</summary>
public sealed class ApolloAdminClient : IDisposable
{
    private readonly HttpClient _http;
    private string? _verifiedPin;

    internal async Task<string> ReadVerifiedPinAsync(CancellationToken cancellation)
    {
        // Even a login challenge completes TLS. No credentials or cookies are needed.
        using var response = await _http.GetAsync("/", HttpCompletionOption.ResponseHeadersRead, cancellation)
            .ConfigureAwait(false);
        return _verifiedPin ?? throw new IOException("Apollo TLS identity unavailable.");
    }
    private readonly CookieContainer? _cookies;

    public ApolloAdminClient(Uri webUi, string certificatePath)
        : this(webUi, certificatePath, null) { }

    public ApolloAdminClient(ApolloHostStatus host)
        : this(host.WebUi, host.CertificatePath, host.TrustedInstalledExecutable) { }

    private ApolloAdminClient(Uri webUi, string? certificatePath, string? installedExecutable)
    {
        if (webUi.Scheme != Uri.UriSchemeHttps || !webUi.IsLoopback)
            throw new ArgumentException("Apollo administration requires local HTTPS.", nameof(webUi));

        byte[]? pin = null;
        if (certificatePath is not null)
        {
            try
            {
                using var certificate = X509Certificate2.CreateFromPem(File.ReadAllText(certificatePath));
                pin = certificate.GetCertHash(HashAlgorithmName.SHA256);
            }
            catch (Exception exception) when (installedExecutable is not null &&
                exception is IOException or UnauthorizedAccessException)
            {
                // An installed service can protect its certificate directory from standard users.
            }
        }
        if (pin is null && installedExecutable is null)
            throw new IOException("Apollo’s public certificate could not be read.");

        _cookies = new CookieContainer();
        var handler = new SocketsHttpHandler
        {
            AllowAutoRedirect = false,
            UseProxy = false,
            CookieContainer = _cookies
        };
        if (pin is null)
        {
            handler.ConnectCallback = (context, cancellation) =>
                ApolloLocalPeer.ConnectAsync(context, webUi.Port, installedExecutable!, cancellation);
        }
        handler.SslOptions.RemoteCertificateValidationCallback = (_, remote, _, _) =>
        {
            if (remote is null) return false;
            using var imported = remote is X509Certificate2 ? null : X509CertificateLoader.LoadCertificate(remote.GetRawCertData());
            var certificate = remote as X509Certificate2 ?? imported!;
            var now = DateTime.Now;
            if (now < certificate.NotBefore || now > certificate.NotAfter) return false;
            var actual = certificate.GetCertHash(HashAlgorithmName.SHA256);
            // An initial pin may be learned only after the TCP callback verifies installed Apollo.
            var expected = Interlocked.CompareExchange(ref pin, actual, null) ?? actual;
            if (!CryptographicOperations.FixedTimeEquals(actual, expected)) return false;
            _verifiedPin = Convert.ToHexStringLower(actual);
            return true;
        };
        _http = new HttpClient(handler)
        {
            BaseAddress = webUi,
            Timeout = TimeSpan.FromSeconds(7),
            MaxResponseContentBufferSize = 2 * 1024 * 1024
        };
    }

    internal ApolloAdminClient(HttpClient http) => _http = http;

    internal static bool MatchesCertificate(X509Certificate2 certificate, byte[] expectedHash, DateTime now) =>
        now >= certificate.NotBefore && now <= certificate.NotAfter &&
        CryptographicOperations.FixedTimeEquals(certificate.GetCertHash(HashAlgorithmName.SHA256), expectedHash);

    public async Task SignInAsync(string username, string password)
    {
        using var response = await _http.PostAsJsonAsync("/api/login", new { username, password }).ConfigureAwait(false);
        CheckResponse(response);
        if (_cookies is not null && _cookies.GetCookies(_http.BaseAddress!)["auth"] is null)
            throw new InvalidOperationException("Apollo did not create a sign-in session.");
    }

    private async Task<JsonElement> ReadClientRowsAsync()
    {
        using var response = await _http.GetAsync("/api/clients/list").ConfigureAwait(false);
        CheckResponse(response);
        using var payload = JsonDocument.Parse(await response.Content.ReadAsStringAsync().ConfigureAwait(false));
        if (!IsSuccessful(payload.RootElement) ||
            !payload.RootElement.TryGetProperty("named_certs", out var devices) || devices.ValueKind != JsonValueKind.Array)
            throw new InvalidOperationException("Apollo did not return a paired-device list.");

        return devices.Clone();
    }

    public async Task<IReadOnlyList<ApolloPairedDevice>> ReadDevicesAsync()
    {
        var devices = await ReadClientRowsAsync().ConfigureAwait(false);
        var result = new List<ApolloPairedDevice>();
        foreach (var item in devices.EnumerateArray())
        {
            string? id = ReadString(item, "uuid");
            if (string.IsNullOrEmpty(id)) continue;
            var name = ReadString(item, "name");
            bool connected = item.TryGetProperty("connected", out var state) && state.ValueKind == JsonValueKind.True;
            result.Add(new(id, string.IsNullOrWhiteSpace(name) ? "Unnamed device" : name, connected));
        }
        return result;
    }

    public Task PairAsync(string pin, string name)
    {
        if (pin.Length != 4 || !pin.All(char.IsAsciiDigit))
            throw new ArgumentException("Enter the four-digit PIN shown in Artemis.");
        return PostCheckedAsync("/api/pin", new { pin, name },
            "Apollo declined the PIN. Select this PC in Artemis again and use the PIN it currently shows.");
    }

    // /api/pin acknowledges a pending exchange without identifying the paired client.
    // Correlate the completed exchange by an unpredictable, single-use device name.
    private const uint LaunchApps = 0x04000000;
    public async Task<bool> PairForStreamingAsync(string pin, string name, CancellationToken cancellation = default)
    {
        var existing = (await ReadDevicesAsync().ConfigureAwait(false)).Select(d => d.Id)
            .ToHashSet(StringComparer.OrdinalIgnoreCase);
        var marker = "Artemis-" + Convert.ToHexStringLower(RandomNumberGenerator.GetBytes(12));
        cancellation.ThrowIfCancellationRequested();
        await PairAsync(pin, marker).ConfigureAwait(false);
        for (int attempt = 0; attempt < 12; attempt++)
        {
            await Task.Delay(350, cancellation).ConfigureAwait(false);
            var rows = (await ReadClientRowsAsync().ConfigureAwait(false)).EnumerateArray().ToArray();
            var matches = rows.Where(row => ReadString(row, "name") == marker).ToArray();
            if (matches.Length == 0) continue;
            if (matches.Length != 1) return false;
            var row = matches[0];
            var id = ReadString(row, "uuid");
            if (string.IsNullOrWhiteSpace(id) || existing.Contains(id) ||
                rows.Count(item => string.Equals(ReadString(item, "uuid"), id, StringComparison.OrdinalIgnoreCase)) != 1 ||
                !row.TryGetProperty("perm", out var mask) || mask.ValueKind != JsonValueKind.Number || !mask.TryGetUInt32(out var permissions) ||
                ReadString(row, "display_mode") is not string displayMode) return false;
            var update = new Dictionary<string, object>
            {
                ["uuid"] = id, ["name"] = name, ["perm"] = permissions | LaunchApps,
                ["display_mode"] = displayMode
            };
            foreach (var field in new[] { "enable_legacy_ordering", "allow_client_commands", "always_use_virtual_display" })
            {
                if (!row.TryGetProperty(field, out var setting) ||
                    setting.ValueKind is not (JsonValueKind.False or JsonValueKind.True)) return false;
                update[field] = setting.GetBoolean();
            }
            foreach (var field in new[] { "do", "undo" })
            {
                if (row.TryGetProperty(field, out var commands) &&
                    (commands.ValueKind != JsonValueKind.Array || commands.GetArrayLength() != 0)) return false;
                update[field] = Array.Empty<object>();
            }
            cancellation.ThrowIfCancellationRequested();
            await PostCheckedAsync("/api/clients/update", update,
                "Pairing completed. Check Launch Apps for this phone in Apollo.").ConfigureAwait(false);
            var saved = await ReadClientRowsAsync().ConfigureAwait(false);
            return saved.EnumerateArray().Any(item => ReadString(item, "uuid") == id &&
                ReadString(item, "name") == name && item.TryGetProperty("perm", out var value) &&
                value.ValueKind == JsonValueKind.Number && value.TryGetUInt32(out var actual) && actual == (permissions | LaunchApps));
        }
        return false;
    }

    public Task ForgetAsync(string id) =>
        PostCheckedAsync("/api/clients/unpair", new { uuid = id }, "Apollo could not forget this device.");

    public Task DisconnectAsync(string id) =>
        PostCheckedAsync("/api/clients/disconnect", new { uuid = id }, "Apollo could not disconnect this device.");

    public async Task StopAsync()
    {
        try
        {
            using var response = await _http.PostAsJsonAsync("/api/quit", new { }).ConfigureAwait(false);
            CheckResponse(response);
        }
        catch (HttpRequestException exception) when (exception.HttpRequestError is
            HttpRequestError.ResponseEnded or HttpRequestError.ConnectionError)
        {
            // Apollo can exit before sending a response. The caller must verify that it stopped.
        }
        catch (OperationCanceledException)
        {
            // The caller verifies whether the local host has stopped.
        }
    }

    private async Task PostCheckedAsync<T>(string route, T values, string failure)
    {
        using var response = await _http.PostAsJsonAsync(route, values).ConfigureAwait(false);
        CheckResponse(response);
        using var payload = JsonDocument.Parse(await response.Content.ReadAsStringAsync().ConfigureAwait(false));
        if (!IsSuccessful(payload.RootElement)) throw new InvalidOperationException(failure);
    }

    private static void CheckResponse(HttpResponseMessage response)
    {
        if (response.StatusCode is HttpStatusCode.Unauthorized or HttpStatusCode.Forbidden)
            throw new ApolloAuthenticationException("Apollo requires sign-in. Check your Apollo username and password.");
        if (response.StatusCode is HttpStatusCode.Found or HttpStatusCode.SeeOther or
            HttpStatusCode.TemporaryRedirect or HttpStatusCode.PermanentRedirect)
            throw new ApolloAuthenticationException(
                "Apollo needs its first-time account setup. Close this window and choose Open Apollo web UI.", requiresSetup: true);
        if (!response.IsSuccessStatusCode)
            throw new InvalidOperationException($"Apollo could not complete the request (HTTP {(int)response.StatusCode}).");
    }

    private static bool IsSuccessful(JsonElement value) =>
        value.ValueKind == JsonValueKind.Object && value.TryGetProperty("status", out var status) &&
        status.ValueKind == JsonValueKind.True;

    private static string? ReadString(JsonElement value, string name) =>
        value.ValueKind == JsonValueKind.Object && value.TryGetProperty(name, out var item) &&
        item.ValueKind == JsonValueKind.String ? item.GetString() : null;

    public void Dispose() => _http.Dispose();
}

public sealed class ApolloAuthenticationException(string message, bool requiresSetup = false) : Exception(message)
{
    public bool RequiresSetup { get; } = requiresSetup;
}
