using HapticBridge.Core.Spatial;
using System.Runtime.InteropServices;
using System.Buffers.Binary;
using System.Diagnostics;
using System.Net;
using System.Net.Security;
using System.Net.Sockets;
using System.Security.Authentication;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Threading.Channels;
using HapticBridge.Core.Models;

namespace HapticBridge.Audio.Wasapi;

/// <summary>One local TLS listener and one capture session. Pairing requires a certificate fingerprint and a secret token.</summary>
public sealed class WirelessHapticServer : IAsyncDisposable
{
    private readonly X509Certificate2 _certificate;
    private readonly TcpListener _listener;
    private readonly IPAddress _address;
    private readonly WirelessPairedDevices _devices;
    private readonly object _sessionGate = new();
    private readonly WirelessAssociationReplayGuard _associationReplayGuard = new();
    private CancellationTokenSource? _activeSession;
    private string? _activeDevice;
    private long _lastPairRequest;
    public event Action<WirelessPinPairing>? PairingRequested;
    public event Action? Authenticated;
    public Func<Task>? BeforeStreaming {get;init;}
    public sealed record ControllerSession(Func<Task> Release, Task<string>? Ended = null);
    public Func<CancellationToken, Task<ControllerSession>>? AcquireControllerSession { get; init; }
    public Func<string, string, CancellationToken, Task<WirelessAssociationResponse>>? AssociationProvider { get; set; }
    private readonly Queue<string> _transitions = new();
    public Func<CancellationToken, Task<(string Address, string Ssid, string Password, int Security)?>>? DirectNetwork { get; set; }
    public string? LocalRoute { get; private set; }
    private long _connectionCount;
    private static readonly SslApplicationProtocol RouteProbeProtocol = new("hb-route-probe-1");
    private readonly SemaphoreSlim _sessionPermit = new(1, 1);
    private static readonly SslApplicationProtocol EventsProtocol = new("hb-controller-4");
    private static readonly SslApplicationProtocol StructuredEventsProtocol = new("hb-controller-6");
    private static readonly SslApplicationProtocol RouteAwareEventsProtocol = new("hb-controller-7");
    private static readonly SslApplicationProtocol GameControlProtocol = new("hb-controller-8");
    private static readonly SslApplicationProtocol GameSettingsProtocol = new("hb-controller-9");
    private static readonly SslApplicationProtocol DurableEventsProtocol = new("hb-controller-5");
    internal static readonly string[] MobileEvents = [
        "Connecting", "Authenticated", "Connection lost", "Rejected", "USB attached", "USB detached",
        "USB permission granted", "USB permission denied", "Live renderer ready", "USB transfer failed",
        "Local playback started", "Local playback ended", "Selected E", "Selected F", "Selected G",
        "Artemis started", "Artemis ended", "USB access required", "Initializing USB", "Local playback failed",
        "Hotspot requested", "Hotspot fallback", "Direct route verified",
        "Stream packets", "Stream gaps", "Late packets", "USB underrun pairs", "Authentication timeout",
        "Network denied", "Artemis failure", "Intentional stop", "Session started",
        "USB vendor ID", "USB product ID", "USB device revision (BCD)", "Active renderer",
        "USB failure stage", "Network stage", "Network jitter ms", "Audio discarded pairs",
        "Audio underrun pairs", "Audio timing recoveries", "Artemis stage", "Local failure stage", "Reported firmware", "Recovery session high", "Recovery session low"];
    private readonly MobileDiagnosticStore _mobileStore;
    private string? _diagnosticDevice;

    public void RecordApolloStage(string stage) => Record(_connectionCount, $"Apollo · {stage}");

    public string[] SessionDiagnostics()
    {
        lock (_transitions) return _transitions.ToArray().Concat(
            _diagnosticDevice is null ? _mobileStore.ReportLatest() : _mobileStore.Report(_diagnosticDevice)).ToArray();
    }

    private void Record(long attempt, string message)
    {
        lock (_transitions)
        {
            if (_transitions.Count == 128) _transitions.Dequeue();
            _transitions.Enqueue($"{DateTimeOffset.UtcNow:O} connection={attempt} {message}");
        }
    }
    public IReadOnlyList<(string Id, string Name)> PairedDevices => _devices.List()
        .Where(device => device.Id != "legacy").Select(device => (device.Id, device.Name)).ToArray();
    public bool LegacyPairingEnabled => _devices.LegacyEnabled;

    public void Revoke(string id)
    {
        lock (_sessionGate)
        {
            _devices.Revoke(id);
            if (_activeDevice == id) _activeSession?.Cancel();
        }
    }
    private readonly WasapiHapticCapture _capture = new();
    private readonly Func<HapticPcmHandler, CancellationToken, Task>? _testCapture;
    private readonly CancellationTokenSource _stop = new();
    private int _disposed;
    private readonly TaskCompletionSource _finalized = new(TaskCreationOptions.RunContinuationsAsynchronously);
    private volatile bool _eventSession;
    private Task? _run;
    private Task? _discovery;
    private Action<WirelessControllerState>? _controller;
    public WirelessLatency Latency { get; init; } = new();
    private static readonly SslApplicationProtocol LatencyProtocol = new(WirelessLatency.Protocol);
    internal static readonly SslApplicationProtocol ControllerProtocol = new("hb-controller-1");
    internal static readonly SslApplicationProtocol ControllerMetadataProtocol = new("hb-controller-2");
    internal static readonly SslApplicationProtocol ControllerAssociationProtocol = new("hb-controller-3");
    private Func<bool>? _companionReady;
    public SessionEvidence? Observations { get; init; }
    public int? GamePid {get;init;}
    public ILiveEventFeed? Integrated { get; init; }
    public Observations? Samples { get; init; }
    public SpatialProfile? SpatialSettings { get; init; }
    public AudioEndpointModel? SpatialEndpoint { get; init; }
    // Process loopback selects a process tree, not a physical endpoint.
    public SpatialPlaybackTelemetry PlaybackTelemetry { get; }=new();
    public bool PrimaryEffectsConfigured => SpatialSettings?.Graph?.PreferAuthorizedEffects==true && Integrated is AuthorizedEventFeed;
    public bool PrimaryEffectsCanOwn => PrimaryEffectsConfigured && Integrated is AuthorizedEventFeed {Policy: not EngineFeedPolicy.ObserveOnly};
    public bool StereoCaptureAvailable => SpatialEndpoint is not null || GamePid is > 0 || TestListeningCapture is not null;
    // The actual game-owned effect stream does not require a Windows audio
    // endpoint. Stereo/process capture is optional fallback evidence only.
    public bool SpatialCaptureAvailable => SpatialSettings is not null && (StereoCaptureAvailable || PrimaryEffectsCanOwn);
    public bool PrimaryEffectsLive => PrimaryEffectsCanOwn && Integrated is AuthorizedEventFeed feed && feed.EffectsAlive(Environment.TickCount64);
    public bool PrimaryEffectsPartial => Integrated is AuthorizedEventFeed feed && feed.Policy==EngineFeedPolicy.PartialIsolated;
    public bool PrimaryEffectsObservationOnly => Integrated is AuthorizedEventFeed feed && feed.Policy==EngineFeedPolicy.ObserveOnly;
    private bool _primaryOwnedOutput;
    public AudioEndpointModel? ListeningEndpoint { get; init; }
    public WirelessHapticCueSource? DiagnosticCues { get; init; }
    public sealed record PhoneConnection(string Name, string Address);
    public PhoneConnection? ConnectedPhone => _paired ? _connectedPhone : null;
    private volatile WirelessControllerMetadata? _controllerMetadata;
    public WirelessControllerMetadata? ControllerMetadata => _paired ? _controllerMetadata : null;
    private void UpdateControllerMetadata(WirelessControllerMetadata metadata)
    {
        _controllerMetadata = metadata;
        Latency.Renderer = metadata.Renderer;
    }

    private sealed record CaptureRoute(string Id, CancellationToken Lifetime);
    private volatile CaptureRoute? _route;

    public async Task<int> PlayEndpointCueAsync(WirelessDiagnosticCue cue, CancellationToken stop)
    {
        var route = _route;
        if (route is null || !HapticCaptureActive)
            throw new InvalidOperationException(Error ?? "Waiting for virtual DualSense WASAPI capture.");
        using var linked = CancellationTokenSource.CreateLinkedTokenSource(stop, route.Lifetime);
        linked.Token.ThrowIfCancellationRequested();
        return await WasapiTestSignal.PlayGripTestAsync(route.Id, cue, linked.Token).ConfigureAwait(false);
    }

    // Diagnostic replay is written into the actual virtual DualSense rear
    // lanes and captured through WASAPI. No direct mobile-provider bypass.
    public async Task<int> PlayEndpointSpatialAsync(short[] samples,CancellationToken stop,Action<int>? queuedFrames=null)
    {
        if(samples is not {Length:>=480 and <=2880000} || samples.Length%2!=0)
            throw new ArgumentException("Expected bounded stereo diagnostic PCM.");
        var route=_route;
        if(route==null || !HapticCaptureActive)throw new InvalidOperationException(Error??"Waiting for virtual DualSense WASAPI capture.");
        using var linked=CancellationTokenSource.CreateLinkedTokenSource(stop,route.Lifetime);
        return await WasapiTestSignal.PlaySpatialAsync(route.Id,samples,linked.Token,queuedFrames).ConfigureAwait(false);
    }

    public bool HapticCaptureActive => _paired && _capture.Status.State == HapticCaptureState.Capturing;
    private PhoneConnection? _connectedPhone;
    public bool IsPaired => _paired;
    private volatile bool _nativePriority;
    public bool NativePriority => _nativePriority && _paired;
    private volatile bool _paired;

    private long _hapticSentAt;
    private int _hapticPeaks;
    public (int Left, int Right) HapticPeaks
    {
        get
        {
            if (!_paired || Volatile.Read(ref _hapticSentAt) == 0 ||
                Stopwatch.GetElapsedTime(Volatile.Read(ref _hapticSentAt)).TotalMilliseconds > 100) return default;
            int packed = Volatile.Read(ref _hapticPeaks);
            return (packed & 65535, packed >>> 16);
        }
    }
    internal Func<HapticPcmHandler, CancellationToken, Task>? TestListeningCapture { get; init; }
    private volatile string? _listeningError;
    public string? ListeningError => _listeningError;

    public WirelessHapticServer(IPAddress address, int port = 37843) : this(address, port, null) { }

    internal WirelessHapticServer(IPAddress address, int port, Func<HapticPcmHandler, CancellationToken, Task>? testCapture)
    {
        if (!address.Equals(IPAddress.Any) && !IsLocalAddress(address) &&
            !(testCapture is not null && IPAddress.IsLoopback(address)))
            throw new ArgumentException("Select a specific local IPv4 interface.", nameof(address));
        _testCapture = testCapture;
        _address = address;
        _mobileStore = new MobileDiagnosticStore(testCapture is null ? Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "HapticBridge", "Diagnostics", "mobile.json") : null);

        if (testCapture is null)
        {
            (_certificate, _pairingToken) = WirelessHostIdentity.Open();
            Fingerprint = Convert.ToHexString(SHA256.HashData(_certificate.RawData));
            _listener = new TcpListener(address, port);
            _devices = new WirelessPairedDevices(Path.Combine(Environment.GetFolderPath(
                Environment.SpecialFolder.LocalApplicationData), "HapticBridge", "Wireless",
                _certificate.Thumbprint + ".phones.json"));
            return;
        }
        _devices = new WirelessPairedDevices(null);
        _pairingToken = RandomNumberGenerator.GetBytes(32);
        using var key = RSA.Create(2048);
        var request = new CertificateRequest("CN=HapticBridge", key, HashAlgorithmName.SHA256,
            RSASignaturePadding.Pkcs1);
        using var generated = request.CreateSelfSigned(DateTimeOffset.UtcNow.AddMinutes(-5), DateTimeOffset.UtcNow.AddDays(1));
        // Schannel needs a Windows key container for server-side TLS.
        byte[] pfx = generated.Export(X509ContentType.Pkcs12);
        try { _certificate = X509CertificateLoader.LoadPkcs12(pfx, null, X509KeyStorageFlags.UserKeySet); }
        finally { CryptographicOperations.ZeroMemory(pfx); }
        Fingerprint = Convert.ToHexString(SHA256.HashData(_certificate.RawData));
        _listener = new TcpListener(address, port);
    }

    public string Fingerprint { get; }
    private volatile string _status = "Stopped";
    private volatile string? _error;
    public string Status => _status;
    public string? Error => _error;
    internal int BoundPort => ((IPEndPoint)_listener.LocalEndpoint).Port;

    public static bool IsLocalAddress(IPAddress address)
    {
        byte[] bytes = address.GetAddressBytes();
        return address.AddressFamily == AddressFamily.InterNetwork && (bytes[0] == 10 ||
            (bytes[0] == 172 && bytes[1] is >= 16 and <= 31) ||
            (bytes[0] == 192 && bytes[1] == 168) ||
            (bytes[0] == 169 && bytes[1] == 254));
    }

    public Task StartAsync(Func<AudioEndpointModel> endpoint, Action<WirelessControllerState>? controller = null,
        Func<bool>? companionReady = null)
        => Start((submit, stop) => _testCapture is null
            ? CaptureWhenAvailableAsync(endpoint, submit, stop)
            : _testCapture(submit, stop), controller, companionReady);

    public Task StartPrimaryAsync(Action<WirelessControllerState> controller,Func<bool> companionReady)
    {
        if(!PrimaryEffectsConfigured)throw new InvalidOperationException("Primary mode requires an explicitly configured authorized effect feed.");
        _primaryOwnedOutput=true;
        // No virtual DualSense/WASAPI haptic endpoint is needed. Native
        // haptics remain on the distinct existing selected Native path.
        return Start((_,stop)=>Task.Delay(Timeout.Infinite,stop),controller,companionReady);
    }

    private bool _cueOnly;
    public Task StartCueTestAsync(WirelessHapticCueSource cues)
    {
        _cueOnly = true;
        return Start((submit, stop) => cues.RunAsync(submit, stop));
    }

    private async Task CaptureWhenAvailableAsync(Func<AudioEndpointModel> findEndpoint, HapticPcmHandler submit,
        CancellationToken stop)
    {
        string connected = _status;
        while (true)
        {
            stop.ThrowIfCancellationRequested();
            try
            {
                AudioEndpointModel endpoint = findEndpoint();
                _status = connected;
                _error = null;
                using var lifetime = CancellationTokenSource.CreateLinkedTokenSource(stop);
                if (endpoint.EndpointType == AudioEndpointType.VirtualDualSense && endpoint.IsActive)
                    _route = new CaptureRoute(endpoint.Id, lifetime.Token);
                try { await _capture.StartAsync(endpoint, submit, stop).ConfigureAwait(false); }
                finally
                {
                    _route = null;
                    lifetime.Cancel();
                }
                if (!stop.IsCancellationRequested)
                    _error = "Haptic capture stopped. Retrying.";
            }
            catch (Exception error) when (!stop.IsCancellationRequested &&
                error is InvalidOperationException or NotSupportedException or System.Runtime.InteropServices.COMException
                    or System.ComponentModel.Win32Exception or IOException or ArgumentException)
            {
                _error = error.Message;
            }
            if (_error is not null) Record(_connectionCount, "Haptic capture unavailable · retrying");
            await Task.Delay(1000, stop).ConfigureAwait(false);
        }
    }

    private Task Start(Func<HapticPcmHandler, CancellationToken, Task> captureSource,
        Action<WirelessControllerState>? controller = null, Func<bool>? companionReady = null)
    {
        if (_run is not null) throw new InvalidOperationException("Server already started.");
        _listener.Start(1);
        _controller = controller;
        _companionReady = companionReady;
        _run = RunAsync(captureSource, _stop.Token);
        if (_testCapture is null) _discovery = DiscoverAsync(_stop.Token);
        return _run;
    }

    private async Task RunAsync(Func<HapticPcmHandler, CancellationToken, Task> captureSource, CancellationToken stop)
    {
        using var slots = new SemaphoreSlim(8, 8);
        var clients = new List<Task>();
        try
        {
            while (!stop.IsCancellationRequested)
            {
                if (!_paired) _status = "Waiting for paired phone";
                await slots.WaitAsync(stop).ConfigureAwait(false);
                TcpClient client;
                try { client = await _listener.AcceptTcpClientAsync(stop).ConfigureAwait(false); }
                catch { slots.Release(); throw; }
                clients.RemoveAll(task => task.IsCompleted);
                clients.Add(HandleAsync(client));
            }
        }
        catch (OperationCanceledException) when (stop.IsCancellationRequested) { }
        catch (SocketException) when (stop.IsCancellationRequested) { }
        catch (ObjectDisposedException) when (stop.IsCancellationRequested) { }
        finally
        {
            await Task.WhenAll(clients).ConfigureAwait(false);
            if (stop.IsCancellationRequested) _status = "Stopped";
        }

        async Task HandleAsync(TcpClient client)
        {
            using (client)
            {
                try { await HandleClientAsync(client, captureSource, stop).ConfigureAwait(false); }
                catch (Exception error) when (stop.IsCancellationRequested &&
                    error is OperationCanceledException or IOException or SocketException or ObjectDisposedException) { }
                catch (Exception error)
                {
                    if (!_paired) _error = error.Message;
                    Record(_connectionCount, $"Client handler ended ({error.GetType().Name})");
                }
                finally { slots.Release(); }
            }
        }
    }

    private async Task HandleClientAsync(TcpClient client,
        Func<HapticPcmHandler, CancellationToken, Task> captureSource, CancellationToken stop)
    {
        if (_testCapture is null && (client.Client.RemoteEndPoint is not IPEndPoint peer ||
            !IsLocalAddress(peer.Address))) return;
        long attempt = Interlocked.Increment(ref _connectionCount);
        string stage = "TLS handshake";
        bool probe = false;
        client.NoDelay = true;
        client.SendBufferSize = 4096;
        using var handshakeTimeout = CancellationTokenSource.CreateLinkedTokenSource(stop);
        handshakeTimeout.CancelAfter(TimeSpan.FromSeconds(10));
        using var stream = new SslStream(client.GetStream(), false);
        try
        {
            await stream.AuthenticateAsServerAsync(new SslServerAuthenticationOptions
            {
                ServerCertificate = _certificate,
                ApplicationProtocols = [RouteProbeProtocol, GameSettingsProtocol, GameControlProtocol, RouteAwareEventsProtocol, StructuredEventsProtocol, DurableEventsProtocol, EventsProtocol, ControllerAssociationProtocol, ControllerMetadataProtocol, ControllerProtocol, LatencyProtocol],
                EnabledSslProtocols = SslProtocols.Tls12 | SslProtocols.Tls13
            }, handshakeTimeout.Token).ConfigureAwait(false);
            probe = stream.NegotiatedApplicationProtocol == RouteProbeProtocol;
            if (!probe) Record(attempt, "TLS established");

            // The random session token provides client authorization after certificate pinning.
            stage = "Windows authorization";
            byte[] request = new byte[32];
            await stream.ReadExactlyAsync(request, handshakeTimeout.Token).ConfigureAwait(false);
            string? device = _devices.Match(request);
            if (device is null && LegacyPairingEnabled &&
                CryptographicOperations.FixedTimeEquals(request, _pairingToken)) device = "legacy";
            bool named = CryptographicOperations.FixedTimeEquals(request, WirelessPinPairing.NamedRequestMarker);
            bool pinPairing = named || CryptographicOperations.FixedTimeEquals(request, WirelessPinPairing.RequestMarker);
            CryptographicOperations.ZeroMemory(request);
            var notice = PairingRequested;
            if (pinPairing && notice is not null)
            {
                stage = "PIN pairing";
                lock (_sessionGate)
                {
                    if (_testCapture is null && _lastPairRequest != 0 &&
                        Stopwatch.GetElapsedTime(_lastPairRequest) < TimeSpan.FromSeconds(5))
                        throw new AuthenticationException("Too many pairing requests. Wait five seconds and retry.");
                    _lastPairRequest = Stopwatch.GetTimestamp();
                }
                var pin = new WirelessPinPairing();
                await pin.ExchangeAsync(stream, Convert.FromHexString(Fingerprint), named, notice,
                    (name, token) =>
                    {
                        var issued = _devices.Add(name, token);
                        return () => _devices.Revoke(issued.Id);
                    }, stop).ConfigureAwait(false);
                return;
            }
            if (device is null)
            {
                await stream.WriteAsync("HBNO"u8.ToArray(), handshakeTimeout.Token).ConfigureAwait(false);
                throw new AuthenticationException("Pairing code rejected.");
            }
            if (stream.NegotiatedApplicationProtocol == RouteProbeProtocol)
            {
                await stream.WriteAsync("HBPR"u8.ToArray(), handshakeTimeout.Token).ConfigureAwait(false);
                return;
            }
            if (!await _sessionPermit.WaitAsync(TimeSpan.FromSeconds(5), stop).ConfigureAwait(false))
                throw new IOException("Another phone session is active.");
            try
            {
                using var active = CancellationTokenSource.CreateLinkedTokenSource(stop);
                ControllerSession? controllerSession = null;
                bool gameSettings=stream.NegotiatedApplicationProtocol==GameSettingsProtocol;
                bool gameControl = gameSettings || stream.NegotiatedApplicationProtocol == GameControlProtocol;
                bool durableEvents = stream.NegotiatedApplicationProtocol == DurableEventsProtocol ||
                    stream.NegotiatedApplicationProtocol == StructuredEventsProtocol ||
                    stream.NegotiatedApplicationProtocol == RouteAwareEventsProtocol || gameControl;
                bool events = durableEvents || stream.NegotiatedApplicationProtocol == EventsProtocol;
                bool controllerAssociation = events || stream.NegotiatedApplicationProtocol == ControllerAssociationProtocol;
                bool controllerMetadata = controllerAssociation || stream.NegotiatedApplicationProtocol == ControllerMetadataProtocol;
                bool controllerDiagnostics = controllerMetadata || stream.NegotiatedApplicationProtocol == ControllerProtocol;
                bool timed = controllerDiagnostics || stream.NegotiatedApplicationProtocol == LatencyProtocol;
                WirelessClock timingClock = default;
                try
                {
                    lock (_sessionGate)
                    {
                        if (!_devices.Contains(device)) throw new AuthenticationException("Pairing was revoked.");
                        _activeDevice = device;
                        _activeSession = active;
                    }
                    lock (_transitions)
                    {
                        // Keep the bounded failure history across reconnects of the same phone.
                        if (_diagnosticDevice != device) _transitions.Clear();
                        _diagnosticDevice = device;
                    }
                    Record(attempt, events ? "Phone authorized · Android events enabled" : "Phone authorized");
                    using (var startup = CancellationTokenSource.CreateLinkedTokenSource(active.Token, handshakeTimeout.Token))
                    {
                        if (BeforeStreaming is {} barrier)
                        {
                            try { await barrier().WaitAsync(startup.Token).ConfigureAwait(false); }
                            catch (Exception wait) when (controllerDiagnostics && wait is ProfilingInProgressException or MaintenanceInProgressException)
                            {
                                // This response is inside the authenticated TLS handshake,
                                // before controller acquisition or any streaming starts.
                                byte[] message = new byte[964];
                                "HBCE"u8.CopyTo(message);
                                int bytes = EncodeControllerDiagnostic(message.AsSpan(4), wait.Message);
                                await stream.WriteAsync(message.AsMemory(0, 4 + bytes), startup.Token).ConfigureAwait(false);
                                throw;
                            }
                        }
                        if (AcquireControllerSession is { } acquire)
                        {
                            stage = _primaryOwnedOutput?"Primary controller/output acquisition":"Virtual DualSense acquisition";
                            try { controllerSession = await acquire(startup.Token).ConfigureAwait(false); }
                            catch (Exception error) when (controllerDiagnostics &&
                                error is InvalidOperationException or UnauthorizedAccessException or System.Runtime.InteropServices.COMException)
                            {
                                byte[] message = new byte[964];
                                "HBCE"u8.CopyTo(message);
                                int bytes = EncodeControllerDiagnostic(message.AsSpan(4), error.Message);
                                await stream.WriteAsync(message.AsMemory(0, 4 + bytes), startup.Token).ConfigureAwait(false);
                                // The peer can close immediately after reading HBCE, racing server disposal.
                                // Classify this reported acquisition failure as a failed session even then.
                                throw new IOException("Controller acquisition failed.", error);
                            }
                            Record(attempt, _primaryOwnedOutput?"Primary controller/output starting":"Virtual DualSense starting");
                        }
                        startup.Token.ThrowIfCancellationRequested();
                        stage = "Protocol acknowledgement";
                        await stream.WriteAsync(_controller is null ? "HB03"u8.ToArray() :
                            _companionReady is null ? "HB04"u8.ToArray() :
                            controllerAssociation ? "HB06"u8.ToArray() : "HB05"u8.ToArray(),
                            startup.Token).ConfigureAwait(false);
                        if (timed) timingClock = await WirelessLatency.SynchronizeAsync(stream, startup.Token).ConfigureAwait(false);
                        if (gameControl)
                            await stream.WriteAsync(CompanionGameControl.CatalogFrame(device,gameSettings), startup.Token).ConfigureAwait(false);
                        startup.Token.ThrowIfCancellationRequested();
                    }
                    Latency.Begin(timingClock.Session, _controller is not null, timed);
                    handshakeTimeout.CancelAfter(Timeout.Infinite);
                    _error = null;
                    _status = $"Connected to {client.Client.RemoteEndPoint}";
                    string address = (client.Client.RemoteEndPoint as IPEndPoint)?.Address.ToString() ?? "";
                    _connectedPhone = new(_devices.NameFor(device) ?? "HapticBridge Mobile", address);
                    LocalRoute = (client.Client.LocalEndPoint as IPEndPoint)?.Address.ToString();
                    Record(attempt, $"Local route {LocalRoute}");
                    _eventSession = events && _controller != null;
                    _paired = true;
                    stage = "Streaming";
                    Record(attempt, "Streaming started");
                    Authenticated?.Invoke();
                    await StreamAsync(captureSource, stream, active.Token, controllerSession,
                        ready => Record(attempt, ready ? "Virtual DualSense ready" : "Virtual DualSense unavailable"),
                        () => Record(attempt, "First controller report accepted"), timed, timingClock,
                        controllerDiagnostics, controllerMetadata, controllerAssociation, events, device != "legacy",
                        gameControl, gameSettings,
                        durableEvents, device)
                        .ConfigureAwait(false);
                }
                finally
                {
                    Latency.Connected = false;
                    lock (_sessionGate) { _activeDevice = null; _activeSession = null; }
                    _eventSession = false;
                    _paired = false;
                    _status = stop.IsCancellationRequested ? "Stopped" : "Waiting for paired phone";
                    LocalRoute = null;
                    _controllerMetadata = null;
                    _connectedPhone = null;
                    Interlocked.Exchange(ref _hapticSentAt, 0);
                    if (controllerSession is not null)
                        await controllerSession.Release().ConfigureAwait(false);
                    Record(attempt, "Session resources released");
                }
            }
            finally { _sessionPermit.Release(); }
        }
        catch (Exception error) when (!stop.IsCancellationRequested &&
            error is IOException or AuthenticationException or OperationCanceledException or TimeoutException or
            System.Runtime.InteropServices.COMException or NotSupportedException or SocketException or InvalidOperationException or UnauthorizedAccessException)
        {
            string detail = error.InnerException is { } cause ? $"{error.Message} {cause.Message}" : error.Message;
            if (!probe && !_paired) _error = detail;
            if (!probe) Record(attempt, $"{stage} ended ({error.GetType().Name}): {detail}");
        }
    }

    private readonly byte[] _pairingToken;
    public string PairingToken => Convert.ToHexString(_pairingToken);
    public string CreateAssociationProof(string apolloUuid, string apolloPin) =>
        WirelessHostAssociation.CreateProof(_certificate, apolloUuid, apolloPin);

    internal static short QuantizeFloat(float sample) => float.IsFinite(sample)
        ? (short)Math.Clamp((int)Math.Round(Math.Clamp(sample, -1, 1) * 32768), -32768, 32767)
        : (short)0;

    private static byte[] ControllerDiagnostic(string? message)
    {
        byte[] frame = new byte[976];
        BinaryPrimitives.WriteInt64BigEndian(frame, -4);
        EncodeControllerDiagnostic(frame.AsSpan(16), message);
        return frame;
    }

    private static int EncodeControllerDiagnostic(Span<byte> payload, string? message)
    {
        int length = 0;
        if (!string.IsNullOrWhiteSpace(message))
            System.Text.Encoding.UTF8.GetEncoder().Convert(message.AsSpan(), payload[2..],
                true, out _, out length, out _);
        BinaryPrimitives.WriteUInt16BigEndian(payload, (ushort)length);
        return 2 + length;
    }

    private async Task StreamAsync(Func<HapticPcmHandler, CancellationToken, Task> captureSource, SslStream stream,
        CancellationToken stop, ControllerSession? controllerSession, Action<bool> readinessChanged, Action firstInput,
        bool timed, WirelessClock timingClock, bool controllerDiagnostics, bool controllerMetadata,
        bool controllerAssociation, bool events, bool namedDevice, bool gameControl, bool gameSettings, bool durableEvents, string device)
    {
        using var session = CancellationTokenSource.CreateLinkedTokenSource(stop);
        var diagnosticQueue = Channel.CreateBounded<byte[]>(new BoundedChannelOptions(512)
        {
            SingleReader = true, SingleWriter = true, FullMode = BoundedChannelFullMode.Wait
        });
        byte[]? diagnosticAck = null;
        var diagnosticStopped = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        long? activeDiagnosticId = null;
        int diagnosticOverflow = 0;
        Task diagnosticWorker = Task.Run(async () =>
        {
            await foreach (byte[] entry in diagnosticQueue.Reader.ReadAllAsync().ConfigureAwait(false))
            {
                try
                {
                    lock (_transitions)
                    {
                        _diagnosticDevice = device;
                        if (!_mobileStore.Accept(device, entry)) continue;
                        if (entry[24] == 31) activeDiagnosticId = BinaryPrimitives.ReadInt64BigEndian(entry);

                    }
                    if (durableEvents && Volatile.Read(ref diagnosticOverflow) == 0)
                        Interlocked.Exchange(ref diagnosticAck, entry);
                    if (entry[24] == 30) diagnosticStopped.TrySetResult();
                }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException)
                {
                    Interlocked.Exchange(ref diagnosticOverflow, 1);
                    Record(_connectionCount, "Android diagnostic storage unavailable");
                }
            }
        });
        void QueueDiagnostic(byte[] entry)
        {
            if (!diagnosticQueue.Writer.TryWrite(entry)) Interlocked.Exchange(ref diagnosticOverflow, 1);
        }
        var associationRequests = Channel.CreateBounded<WirelessAssociationRequest>(new BoundedChannelOptions(1)
        {
            SingleReader = true, SingleWriter = true, FullMode = BoundedChannelFullMode.Wait
        });
        var associationResponses = Channel.CreateBounded<byte[]>(new BoundedChannelOptions(8)
        {
            SingleReader = true, SingleWriter = true, FullMode = BoundedChannelFullMode.Wait
        });
        var queue = Channel.CreateBounded<byte[]>(new BoundedChannelOptions(4)
        {
            SingleReader = DiagnosticCues is null && SpatialSettings is null,
            SingleWriter = DiagnosticCues is null && SpatialSettings is null,
            FullMode = BoundedChannelFullMode.DropOldest
        });
        long sequence = 0;
        var clock = Stopwatch.StartNew();
        var pending = new byte[960];
        int used = 0;
        var continuity = new WasapiPacketContinuity();
        long sourceNs = 0, captureNs = 0;
        bool controlled = _cueOnly || _testCapture is not null;
        HapticPcmHandler onPacket = (format, packet, bytes) =>
        {
            if (format.SampleRate != 48000 || format.BitsPerSample is not (16 or 32) ||
                (format.Encoding != WasapiSampleEncoding.Pcm && format.Encoding != WasapiSampleEncoding.Float))
                throw new NotSupportedException("The haptic capture format is unsupported.");
            var decision = continuity.Observe(packet);
            if (decision.Reset)
            {
                used = 0;
                if (sequence != 0) sequence++;
            }
            int sourceBytes = format.BitsPerSample / 8;
            long availableAt = timed && Latency.Enabled(WirelessLatency.Haptic) ? WirelessLatency.Now : 0;
            for (int offset = -decision.SilenceFrames * 2 * sourceBytes + decision.SkipFrames * 2 * sourceBytes;
                 offset < bytes.Length; offset += sourceBytes)
            {
                if (used == 0)
                {
                    captureNs = availableAt;
                    sourceNs = offset >= 0 && availableAt != 0 && packet.QpcTime100Ns != 0 &&
                        (packet.Flags & WasapiCaptureFlags.TimestampError) == 0
                        ? (long)packet.QpcTime100Ns * 100 + offset / (2 * sourceBytes) * 1_000_000_000L / 48000 : 0;
                }
                short value;
                if (offset < 0) value = 0;
                else if (format.Encoding == WasapiSampleEncoding.Float)
                {
                    value = QuantizeFloat(BinaryPrimitives.ReadSingleLittleEndian(bytes[offset..]));
                }
                else value = BinaryPrimitives.ReadInt16LittleEndian(bytes[offset..]);
                BinaryPrimitives.WriteInt16LittleEndian(pending.AsSpan(used), value);
                used += 2;
                if (used != pending.Length) continue;
                bool trace = captureNs != 0;
                byte[] frame = new byte[976 + (timed ? 1 : 0) + (trace ? WirelessLatency.Bytes : 0)];
                BinaryPrimitives.WriteInt64BigEndian(frame, sequence++);
                BinaryPrimitives.WriteInt64BigEndian(frame.AsSpan(8), clock.ElapsedMilliseconds);
                pending.CopyTo(frame, 16);
                if (trace)
                {
                    var option = frame.AsSpan(977);
                    WirelessLatency.Write(option, 0, sourceNs);
                    WirelessLatency.Write(option, 1, captureNs);
                    WirelessLatency.Write(option, 2, WirelessLatency.Now);
                    WirelessLatency.Write(option, 4, controlled ? 1 : 0);
                }
                queue.Writer.TryWrite(frame);
                used = 0;
            }
        };
        var hapticGate = new object();
        bool diagnosticsOwnOutput = false;
        var renderer = SpatialCaptureAvailable
            ? new SpatialSessionRenderer(SpatialSettings!,SpatialSettings?.Graph?.PreferAuthorizedEffects==true?SpatialProfile.Universal with {Strength=SpatialSettings.Strength}:null) : null;
        var generated = new short[480];
        var priority = new NativePriority();
        _nativePriority = false;
        PlaybackTelemetry.Reset();
        Task capture = DiagnosticCues is null && renderer is null ? captureSource(onPacket, session.Token) :
            captureSource((format, packet, bytes) =>
            {
                lock (hapticGate)
                {
                    if (diagnosticsOwnOutput) return;

                    if (renderer is not null)
                    {
                        long now = Environment.TickCount64;
                        if (format.Encoding == WasapiSampleEncoding.Float)
                        {
                            foreach (float value in MemoryMarshal.Cast<byte,float>(bytes))
                                if (float.IsFinite(value) && Math.Abs(value)>8.5/32768)
                                { priority.Observe([QuantizeFloat(value)],now); break; }
                        }
                        else priority.Observe(MemoryMarshal.Cast<byte,short>(bytes),now);
                        if (!priority.Active(now)) { _nativePriority=false; used=0; return; }
                        if (!_nativePriority)
                        {
                            _nativePriority=true;
                            used=0;
                            while (queue.Reader.TryRead(out _)) { }
                        }
                    }
                    onPacket(format, packet, bytes);
                }
            }, session.Token);
        Task? diagnostic = DiagnosticCues?.RunAsync((format, packet, bytes) =>
        {
            lock (hapticGate)
                if (diagnosticsOwnOutput) onPacket(format, packet, bytes);
        }, session.Token, owns =>
        {
            lock (hapticGate)
            {
                diagnosticsOwnOutput = controlled = owns;
                used = 0;
                while (queue.Reader.TryRead(out _)) { }
            }
        });
        var audioFrames = Channel.CreateBounded<byte[]>(new BoundedChannelOptions(4)
        {
            SingleReader = true, SingleWriter = true, FullMode = BoundedChannelFullMode.DropOldest
        });
        Task? listening = _companionReady is not null && (ListeningEndpoint is not null || renderer is not null || TestListeningCapture is not null)
            ? CaptureListeningAsync() : null;
        Task? sender = null;
        Task? input = null;
        Task? associationWorker = controllerAssociation ? RunAssociationWorkerAsync() : null;
        Task<string>? controllerEnded = controllerSession?.Ended;
        string? controllerFailure = null;
        try
        {
            sender = SendAsync();
            if (_controller is { } controller)
                input = WirelessControllerReader.RunAsync(stream, controller, session.Token, _companionReady is not null,
                    firstInput, timed ? Latency : null, timingClock,
                    controllerMetadata ? UpdateControllerMetadata : null,
                    controllerAssociation ? QueueAssociationRequest : null, controllerAssociation, events ? QueueDiagnostic : null,
                    gameControl, gameControl ? request => CompanionGameControl.TryApplyAuthenticated(device,
                        request.GameId, request.Strength, request.UniversalSpatial, request.Revision, request.Launch, session.Token) : null);
            else if (timed)
                input = WirelessControllerReader.RunTelemetryAsync(stream, Latency, timingClock, session.Token,
                    controllerMetadata ? UpdateControllerMetadata : null);
            Task completed = await Task.WhenAny(capture, sender, input ?? capture, (Task?)controllerEnded ?? capture)
                .ConfigureAwait(false);
            if (controllerEnded is not null && completed == controllerEnded)
            {
                stop.ThrowIfCancellationRequested();
                controllerFailure = await controllerEnded.ConfigureAwait(false);
            }
            else await completed.ConfigureAwait(false);
        }
        finally
        {
            session.Cancel();
            diagnosticQueue.Writer.TryComplete();
            await diagnosticWorker.ConfigureAwait(false);
            if (Volatile.Read(ref _disposed) != 0 && activeDiagnosticId is long finished)
            {
                try { lock (_transitions) _mobileStore.Remove(device, finished); }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException)
                { Record(_connectionCount, "Android diagnostic cleanup unavailable"); }
            }
            associationRequests.Writer.TryComplete();
            associationResponses.Writer.TryComplete();
            queue.Writer.TryComplete();
            try { await capture.ConfigureAwait(false); }
            catch (OperationCanceledException) when (session.IsCancellationRequested) { }
            finally
            {
                try
                {
                    if (sender is not null) await sender.ConfigureAwait(false);
                }
                catch (OperationCanceledException) when (session.IsCancellationRequested) { }
                finally
                {
                    try
                    {
                        try { if (input is not null) await input.ConfigureAwait(false); }
                        catch (OperationCanceledException) when (session.IsCancellationRequested) { }
                    }
                    finally
                    {
                            try { if (associationWorker is not null) await associationWorker.ConfigureAwait(false); }
                        finally
                        {
                                try { if (listening is not null) await listening.ConfigureAwait(false); }
                                finally
                                {
                                    try { if (diagnostic is not null) await diagnostic.ConfigureAwait(false); }
                                    catch (OperationCanceledException) when (session.IsCancellationRequested) { }
                                }
                        }
                    }
                }
            }
        }
        if (controllerFailure is not null)
        {
            if (controllerDiagnostics)
            {
                using var deadline = CancellationTokenSource.CreateLinkedTokenSource(stop);
                deadline.CancelAfter(350);
                // The final zero byte is the negotiated latency flags field.
                byte[] record = new byte[977];
                ControllerDiagnostic(controllerFailure).CopyTo(record, 0);
                await stream.WriteAsync(record, deadline.Token).ConfigureAwait(false);
            }
            throw new InvalidOperationException(controllerFailure);
        }

        async Task CaptureListeningAsync()
        {
            var audio = new WasapiHapticCapture();
            byte[] packet = NewAudioPacket();
            int offset = 16;
            var continuity = new WasapiPacketContinuity();
            var eventClock = new EventClock(renderer == null ? null : Integrated, (pcm, events, now,engineOwned) =>
            {
                if (renderer == null) return;
                var spatialEvent = renderer.Render(pcm,generated,events,now,engineOwned);
                Samples?.Offer(renderer.Features,pcm,now,events,renderer.FineFeatures,engineOwned);
                lock (hapticGate)
                {
                    if (!(_nativePriority=priority.Active(Environment.TickCount64)) && !diagnosticsOwnOutput)
                    {
                        Observations?.Observe(spatialEvent);
                        PlaybackTelemetry.ObserveOutput(engineOwned,SpatialSettings?.Version==1,now);
                        var frame = new byte[timed ? 977 : 976];
                        BinaryPrimitives.WriteInt64BigEndian(frame, sequence++);
                        BinaryPrimitives.WriteInt64BigEndian(frame.AsSpan(8), clock.ElapsedMilliseconds);
                        MemoryMarshal.AsBytes(generated.AsSpan()).CopyTo(frame.AsSpan(16));
                        queue.Writer.TryWrite(frame);
                    }
                }
            }, EventClock.TailFor(SpatialSettings), SpatialSettings?.Graph?.PreferAuthorizedEffects == true, () => renderer?.Discontinuity());
            using var ticks = CancellationTokenSource.CreateLinkedTokenSource(session.Token);
            var eventsTask = eventClock.Run(ticks.Token);
            _listeningError = null;
            try
            {
                if (TestListeningCapture is { } synthetic)
                    await synthetic(Copy, session.Token).ConfigureAwait(false);
                else if(GamePid is int pid)
                    await ProcessLoopback.Run(pid,Copy,session.Token).ConfigureAwait(false);
                else if((ListeningEndpoint ?? SpatialEndpoint) is { } endpoint)
                    await audio.StartStereoAsync(endpoint, Copy, session.Token).ConfigureAwait(false);
                else if(PrimaryEffectsConfigured)
                {
                    _listeningError=PrimaryEffectsCanOwn?"Stereo fallback unavailable; live authorized effects remain enabled.":"Stereo fallback unavailable; engine observation only, no spatial haptic output.";
                    await Task.Delay(Timeout.Infinite,session.Token).ConfigureAwait(false);
                }
                if(!session.IsCancellationRequested)
                {
                    _listeningError="Stereo capture ended before the wireless session stopped.";
                    if(PrimaryEffectsConfigured)await Task.Delay(Timeout.Infinite,session.Token).ConfigureAwait(false);
                }
            }
            catch (OperationCanceledException) when (session.IsCancellationRequested) { }
            catch (Exception error) when (error is IOException or NotSupportedException or ArgumentException or
                InvalidOperationException or System.Runtime.InteropServices.COMException)
            {
                _listeningError = error.Message;
                // A failed optional stereo capture must not terminate the
                // independently healthy authorized source/event clock. If it
                // goes stale too, the renderer naturally returns to silence.
                if(PrimaryEffectsConfigured)
                    try{await Task.Delay(Timeout.Infinite,session.Token).ConfigureAwait(false);}
                    catch(OperationCanceledException)when(session.IsCancellationRequested){}
            }
            finally { ticks.Cancel(); await eventsTask.ConfigureAwait(false); }

            void Copy(HapticPcmFormat format, HapticPcmPacket info, ReadOnlySpan<byte> stereo)
            {
                var decision = continuity.Observe(info);
                if (decision.Reset) { offset = 16; renderer?.Discontinuity(); }
                int width = format.BitsPerSample / 8;
                for (int i = -decision.SilenceFrames * 2 * width + decision.SkipFrames * 2 * width;
                     i < stereo.Length; i += width)
                {
                    short sample = i < 0 ? (short)0 : format.Encoding == WasapiSampleEncoding.Float
                        ? QuantizeFloat(BinaryPrimitives.ReadSingleLittleEndian(stereo[i..]))
                        : BinaryPrimitives.ReadInt16LittleEndian(stereo[i..]);
                    BinaryPrimitives.WriteInt16LittleEndian(packet.AsSpan(offset), sample);
                    offset += 2;
                    if (offset != packet.Length) continue;
                    BinaryPrimitives.WriteInt64BigEndian(packet.AsSpan(8), clock.ElapsedMilliseconds);
                    if (renderer is not null)
                    {
                        long now=Environment.TickCount64;
                        PlaybackTelemetry.ObserveStereo(now);
                        eventClock.Submit(MemoryMarshal.Cast<byte, short>(packet.AsSpan(16)), now);
                    }
                    if (ListeningEndpoint is not null || (TestListeningCapture is not null && !SpatialCaptureAvailable))
                        audioFrames.Writer.TryWrite(packet);
                    packet = NewAudioPacket();
                    offset = 16;
                }
            }
        }

        void QueueAssociationRequest(WirelessAssociationRequest request)
        {
            if (!_associationReplayGuard.TryAccept(request.Id))
                throw new IOException("A wireless association request was replayed.");
            if (!associationRequests.Writer.TryWrite(request))
                throw new IOException("Too many wireless association requests on one session.");
        }

        async Task RunAssociationWorkerAsync()
        {
            await foreach (var request in associationRequests.Reader.ReadAllAsync(session.Token).ConfigureAwait(false))
            {
                WirelessAssociationResponse response;
                try
                {
                    if (AssociationProvider is not { } provider)
                        response = new(WirelessAssociationStatus.Unsupported);
                    else
                    {
                        using var requestTimeout = CancellationTokenSource.CreateLinkedTokenSource(session.Token);
                        requestTimeout.CancelAfter(TimeSpan.FromSeconds(3));
                        response = await provider(request.ApolloUuid, request.ApolloPin, requestTimeout.Token)
                            .ConfigureAwait(false);
                        if (response is null) response = new(WirelessAssociationStatus.HostUnavailable);
                    }
                }
                catch (OperationCanceledException) when (session.IsCancellationRequested) { throw; }
                catch (Exception error) when (error is OperationCanceledException or IOException or InvalidOperationException or
                    System.Security.Cryptography.CryptographicException or System.Xml.XmlException or UnauthorizedAccessException)
                { response = new(WirelessAssociationStatus.HostUnavailable); }

                Record(_connectionCount, $"Apollo association · {response.Status}");
                foreach (byte[] frame in WirelessHostAssociation.CreateResponseFrames(request, response, clock.ElapsedMilliseconds))
                    await associationResponses.Writer.WriteAsync(frame, session.Token).ConfigureAwait(false);
            }
        }

        async Task<byte[]?> PrepareDirectAsync()
        {
            if (!events || !namedDevice || _controller is null || DirectNetwork is not { } provision ||
                !_address.Equals(IPAddress.Any)) return null;
            try
            {
                var result = await provision(session.Token).ConfigureAwait(false);
                if (result is not { } offer || offer.Address == LocalRoute) return null;
                byte[] frame = new byte[976];
                BinaryPrimitives.WriteInt64BigEndian(frame, -6);
                var content = System.Text.Json.JsonSerializer.SerializeToUtf8Bytes(new {
                    offer.Address, offer.Ssid, offer.Password, offer.Security
                });
                try
                {
                    if (content.Length > 958) return null;
                    BinaryPrimitives.WriteUInt16BigEndian(frame.AsSpan(16), (ushort)content.Length);
                    content.CopyTo(frame, 18);
                    return frame;
                }
                finally { CryptographicOperations.ZeroMemory(content); }
            }
            catch (Exception)
            {
                Record(_connectionCount, "Hotspot unavailable · continuing on existing network");
                return null;
            }
        }

        async Task SendAsync()
        {
            Task<byte[]?>? direct = Task.Run(PrepareDirectAsync);
            long nextDirectAttempt = clock.ElapsedMilliseconds + 60000;
            byte[] idle = new byte[976];
            byte[] readiness = new byte[976];
            byte[] meta = timed ? new byte[977 + WirelessLatency.Bytes] : [];
            long lastInputEcho = -1, lastProbe = 0, lastSyncEcho = 0;
            BinaryPrimitives.WriteInt64BigEndian(readiness, -2);
            bool? ready = null;
            string? reportedError = null;
            long lastHaptic = -100, nextCatalog=0;
            byte[]? previousCatalog=null;
            BinaryPrimitives.WriteInt64BigEndian(idle, -1);
            while (!session.IsCancellationRequested)
            {
                byte[]? ack = Interlocked.Exchange(ref diagnosticAck, null);
                if (ack is not null)
                {
                    byte[] acknowledgment = new byte[976];
                    BinaryPrimitives.WriteInt64BigEndian(acknowledgment, -8);
                    ack.AsSpan(0, 16).CopyTo(acknowledgment.AsSpan(16));
                    await WriteAsync(acknowledgment).ConfigureAwait(false);
                }
                if (events && Volatile.Read(ref _disposed) != 0)
                {
                    byte[] goodbye = new byte[976];
                    BinaryPrimitives.WriteInt64BigEndian(goodbye, -7);
                    await WriteAsync(goodbye).ConfigureAwait(false);
                    if (durableEvents)
                    {
                        await Task.WhenAny(diagnosticStopped.Task, Task.Delay(250, session.Token)).ConfigureAwait(false);
                        byte[]? finalAck = Interlocked.Exchange(ref diagnosticAck, null);
                        if (finalAck is not null)
                        {
                            byte[] acknowledgment = new byte[976];
                            BinaryPrimitives.WriteInt64BigEndian(acknowledgment, -8);
                            finalAck.AsSpan(0, 16).CopyTo(acknowledgment.AsSpan(16));
                            await WriteAsync(acknowledgment).ConfigureAwait(false);
                        }
                    }
                    Record(_connectionCount, "Wireless paused intentionally");
                    _finalized.TrySetResult();
                    return;
                }
                if (direct is { IsCompletedSuccessfully: true })
                {
                    var offerFrame = await direct.ConfigureAwait(false);
                    direct = null;
                    if (offerFrame != null)
                    {
                        try
                        {
                            await WriteAsync(offerFrame).ConfigureAwait(false);
                            Record(_connectionCount, "Direct connection offered");
                        }
                        finally { CryptographicOperations.ZeroMemory(offerFrame); CryptographicOperations.ZeroMemory(meta); }
                    }
                }
                if (direct is null && clock.ElapsedMilliseconds >= nextDirectAttempt && !session.IsCancellationRequested)
                {
                    nextDirectAttempt = clock.ElapsedMilliseconds + 60000;
                    direct = Task.Run(PrepareDirectAsync);
                }
                while (associationResponses.Reader.TryRead(out byte[]? associationFrame))
                    await WriteAsync(associationFrame).ConfigureAwait(false);
                // The authenticated session can outlive host permission or
                // profile changes. Refresh only on change, at a bounded rate.
                if(gameControl && clock.ElapsedMilliseconds>=nextCatalog)
                {
                    nextCatalog=clock.ElapsedMilliseconds+1000;
                    var catalog=CompanionGameControl.CatalogFrame(device,gameSettings);
                    if(previousCatalog==null || !catalog.AsSpan().SequenceEqual(previousCatalog))
                    {
                        await WriteAsync(catalog).ConfigureAwait(false);
                        previousCatalog=catalog;
                    }
                }
                bool? current = _companionReady?.Invoke();
                if (controllerDiagnostics && current.HasValue)
                {
                    // Video and controller ownership can start before a haptic audio endpoint exists.
                    current = current.Value && controllerSession is not null;
                    string? error = current.Value ? null : _error;
                    if (!string.Equals(error, reportedError, StringComparison.Ordinal))
                    {
                        await WriteAsync(ControllerDiagnostic(error)).ConfigureAwait(false);
                        reportedError = error;
                    }
                }
                if (current.HasValue && current != ready)
                {
                    ready = current;
                    readiness[16] = ready.Value ? (byte)1 : (byte)0;
                    await WriteAsync(readiness).ConfigureAwait(false);
                    readinessChanged(ready.Value);
                }
                byte[] frame;
                using (var idleTimeout = CancellationTokenSource.CreateLinkedTokenSource(session.Token))
                {
                    idleTimeout.CancelAfter(listening is null ? 100 : 5);
                    try { frame = await queue.Reader.ReadAsync(idleTimeout.Token).ConfigureAwait(false); }
                    catch (OperationCanceledException) when (!session.IsCancellationRequested)
                    {
                        if (listening is not null && clock.ElapsedMilliseconds - lastHaptic < 100)
                        {
                            await SendAudioAsync().ConfigureAwait(false);
                            continue;
                        }
                        BinaryPrimitives.WriteInt64BigEndian(idle.AsSpan(8), clock.ElapsedMilliseconds);
                        frame = idle;
                    }
                }
                if (frame == idle || clock.ElapsedMilliseconds - BinaryPrimitives.ReadInt64BigEndian(frame.AsSpan(8)) <= 40)
                {
                    await WriteAsync(frame).ConfigureAwait(false);
                    if (frame == idle) Volatile.Write(ref _hapticPeaks, 0);
                    else RecordHapticPeak(frame);
                    lastHaptic = clock.ElapsedMilliseconds;
                }
                await SendAudioAsync().ConfigureAwait(false);
            }

            async Task SendAudioAsync()
            {
                for (int i = 0; i < 2 && audioFrames.Reader.TryRead(out byte[]? audio); i++)
                {
                    if (clock.ElapsedMilliseconds - BinaryPrimitives.ReadInt64BigEndian(audio.AsSpan(8)) <= 40)
                        await WriteAsync(audio).ConfigureAwait(false);
                }
            }

            async Task WriteAsync(byte[] frame)
            {
                using var deadline = CancellationTokenSource.CreateLinkedTokenSource(session.Token);
                deadline.CancelAfter(TimeSpan.FromMilliseconds(350));
                int bytes = frame.Length;
                long send = 0, id = -1;
                byte[] outgoing = frame;
                if (timed)
                {
                    bool traced = bytes > 977;
                    var echo = Volatile.Read(ref Latency.CompletedInput);
                    bool echoReady = echo is not null && echo.Id != lastInputEcho && Latency.Enabled(WirelessLatency.Input);
                    var clockReply = Latency.LatestSync;
                    bool refresh = Latency.Enabled(WirelessLatency.Input | WirelessLatency.Haptic) &&
                        (lastProbe == 0 || lastProbe < Latency.ResetAt || WirelessLatency.Now - lastProbe >= 5_000_000_000);
                    bool syncEcho = clockReply is not null && clockReply.WindowsSend != lastSyncEcho;
                    bool extended = traced || echoReady || refresh || syncEcho;
                    if (!traced)
                    {
                        frame.AsSpan(0, 976).CopyTo(meta);
                        outgoing = meta;
                        if (extended) meta.AsSpan(977).Clear();
                    }
                    if (echoReady)
                    {
                        lastInputEcho = echo!.Id;
                        var data = outgoing.AsSpan(977);
                        WirelessLatency.Write(data, 5, echo.Id + 1);
                        WirelessLatency.Write(data, 6, echo.Received);
                        WirelessLatency.Write(data, 7, echo.Decoded);
                        WirelessLatency.Write(data, 8, echo.Queued);
                        WirelessLatency.Write(data, 9, echo.Dequeued);
                        WirelessLatency.Write(data, 10, echo.Submitted);
                        WirelessLatency.Write(data, 11, echo.Completed);
                        WirelessLatency.Write(data, 12, echo.Callback);
                        WirelessLatency.Write(data, 18, echo.Send);
                        if (echo.EventAge is >= 0 and <= 10_000_000_000)
                            WirelessLatency.Write(data, 19, echo.EventAge + 1);
                    }
                    if (refresh)
                    {
                        lastProbe = WirelessLatency.Now;
                        Volatile.Write(ref Latency.ProbeSent, lastProbe);
                        WirelessLatency.Write(outgoing.AsSpan(977), 13, lastProbe);
                    }
                    if (syncEcho)
                    {
                        lastSyncEcho = clockReply!.WindowsSend;
                        var fields = outgoing.AsSpan(977);
                        WirelessLatency.Write(fields, 14, clockReply.WindowsSend);
                        WirelessLatency.Write(fields, 15, clockReply.AndroidReceive);
                        WirelessLatency.Write(fields, 16, clockReply.AndroidSend);
                        WirelessLatency.Write(fields, 17, clockReply.WindowsReceive);
                    }
                    outgoing[976] = (byte)(Latency.Selected | (extended ? WirelessLatency.Data : 0));
                    bytes = extended ? meta.Length : 977;
                    if (traced)
                    {
                        send = WirelessLatency.Now;
                        id = BinaryPrimitives.ReadInt64BigEndian(frame);
                        WirelessLatency.Write(outgoing.AsSpan(977), 3, send);
                    }
                }
                try
                {
                    await stream.WriteAsync(outgoing.AsMemory(0, bytes), deadline.Token).ConfigureAwait(false);
                    if (send != 0) Latency.Add(timingClock.Session, "Windows socket write", id, WirelessLatency.Now - send, origin: WirelessLatency.Read(outgoing.AsSpan(977), 1));
                }
                catch (OperationCanceledException error) when (!session.IsCancellationRequested)
                {
                    throw new IOException("Wi-Fi write blocked for 350 ms.", error);
                }
            }
        }
    }

    private void RecordHapticPeak(ReadOnlySpan<byte> packet)
    {
        int left = 0, right = 0;
        for (int i = 16; i < 976; i += 4)
        {
            left = Math.Max(left, Math.Abs((int)BinaryPrimitives.ReadInt16LittleEndian(packet[i..])));
            right = Math.Max(right, Math.Abs((int)BinaryPrimitives.ReadInt16LittleEndian(packet[(i + 2)..])));
        }
        Volatile.Write(ref _hapticPeaks, left | right << 16);
        Volatile.Write(ref _hapticSentAt, Stopwatch.GetTimestamp());
    }

    private static byte[] NewAudioPacket()
    {
        byte[] packet = new byte[976];
        BinaryPrimitives.WriteInt64BigEndian(packet, -3);
        return packet;
    }

    private async Task DiscoverAsync(CancellationToken stop)
    {
        try
        {
            using var receiver = new UdpClient(new IPEndPoint(IPAddress.Any, 37844));
            using var boundReply = _address.Equals(IPAddress.Any) ? null : new UdpClient(new IPEndPoint(_address, 0));
            var reply = boundReply ?? receiver;
            byte[] payload = System.Text.Encoding.UTF8.GetBytes("HB HERE " + Environment.MachineName);
            byte[] identified = System.Text.Encoding.UTF8.GetBytes($"HB HERE2 {Fingerprint} {Environment.MachineName}");
            while (!stop.IsCancellationRequested)
            {
                var request = await receiver.ReceiveAsync(stop).ConfigureAwait(false);
                if (!IsLocalAddress(request.RemoteEndPoint.Address)) continue;
                if (request.Buffer.AsSpan().SequenceEqual("HB DISCOVER"u8))
                    await reply.SendAsync(payload, request.RemoteEndPoint, stop).ConfigureAwait(false);
                if (request.Buffer.AsSpan().SequenceEqual("HB DISCOVER2"u8))
                    await reply.SendAsync(identified, request.RemoteEndPoint, stop).ConfigureAwait(false);
            }
        }
        catch (OperationCanceledException) when (stop.IsCancellationRequested) { }
        catch (SocketException error) { System.Diagnostics.Trace.TraceWarning("HapticBridge discovery: {0}", error.Message); }
    }

    public async ValueTask DisposeAsync()
    {
        if (Interlocked.Exchange(ref _disposed, 1) != 0) return;
        if (_eventSession) await Task.WhenAny(_finalized.Task, Task.Delay(250)).ConfigureAwait(false);
        _stop.Cancel();
        _listener.Stop();
        try
        {
            await Task.WhenAll(_run ?? Task.CompletedTask, _discovery ?? Task.CompletedTask).ConfigureAwait(false);
        }
        finally
        {
            CryptographicOperations.ZeroMemory(_pairingToken);
            _certificate.Dispose();
            _stop.Dispose();
        }
    }
}
