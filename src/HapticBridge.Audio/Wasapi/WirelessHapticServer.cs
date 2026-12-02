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
    private CancellationTokenSource? _activeSession;
    private string? _activeDevice;
    private long _lastPairRequest;
    public event Action<WirelessPinPairing>? PairingRequested;
    public event Action? Authenticated;
    public Func<CancellationToken, Task<Func<Task>>>? AcquireControllerSession { get; init; }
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
    private Task? _run;
    private Task? _discovery;
    private Action<WirelessControllerState>? _controller;
    private Func<bool>? _companionReady;
    public AudioEndpointModel? ListeningEndpoint { get; init; }
    public WirelessHapticCueSource? DiagnosticCues { get; init; }
    public sealed record PhoneConnection(string Name, string Address);
    public PhoneConnection? ConnectedPhone => _paired ? _connectedPhone : null;
    public bool HapticCaptureActive => _paired && _capture.Status.State == HapticCaptureState.Capturing;
    private PhoneConnection? _connectedPhone;
    public bool IsPaired => _paired;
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

    public Task StartCueTestAsync(WirelessHapticCueSource cues) => Start((submit, stop) => cues.RunAsync(submit, stop));

    private async Task CaptureWhenAvailableAsync(Func<AudioEndpointModel> findEndpoint, HapticPcmHandler submit,
        CancellationToken stop)
    {
        string connected = _status;
        AudioEndpointModel endpoint;
        while (true)
        {
            stop.ThrowIfCancellationRequested();
            try { endpoint = findEndpoint(); break; }
            catch (InvalidOperationException error)
            {
                _status = "Paired. Waiting for virtual DualSense";
                _error = error.Message;
                await Task.Delay(1000, stop).ConfigureAwait(false);
            }
        }
        _status = connected;
        _error = null;
        await _capture.StartAsync(endpoint, submit, stop).ConfigureAwait(false);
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
        try
        {
            while (!stop.IsCancellationRequested)
            {
                _status = "Waiting for paired phone";
                using var client = await _listener.AcceptTcpClientAsync(stop).ConfigureAwait(false);
                if (_testCapture is null && (client.Client.RemoteEndPoint is not IPEndPoint peer ||
                    !IsLocalAddress(peer.Address))) continue;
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
                        EnabledSslProtocols = SslProtocols.Tls12 | SslProtocols.Tls13
                    }, handshakeTimeout.Token).ConfigureAwait(false);

                    // The random session token provides client authorization after certificate pinning.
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
                        if (_testCapture is null && _lastPairRequest != 0 &&
                            Stopwatch.GetElapsedTime(_lastPairRequest) < TimeSpan.FromSeconds(5))
                            throw new AuthenticationException("Too many pairing requests. Wait five seconds and retry.");
                        _lastPairRequest = Stopwatch.GetTimestamp();
                        var pin = new WirelessPinPairing();
                        await pin.ExchangeAsync(stream, Convert.FromHexString(Fingerprint), named, notice,
                            (name, token) =>
                            {
                                var issued = _devices.Add(name, token);
                                return () => _devices.Revoke(issued.Id);
                            }, stop).ConfigureAwait(false);
                        continue;
                    }
                    if (device is null)
                    {
                        await stream.WriteAsync("HBNO"u8.ToArray(), handshakeTimeout.Token).ConfigureAwait(false);
                        throw new AuthenticationException("Pairing code rejected.");
                    }
                    using var active = CancellationTokenSource.CreateLinkedTokenSource(stop);
                    Func<Task>? releaseController = null;
                    try
                    {
                        lock (_sessionGate)
                        {
                            if (!_devices.Contains(device)) throw new AuthenticationException("Pairing was revoked.");
                            _activeDevice = device;
                            _activeSession = active;
                        }
                        if (AcquireControllerSession is { } acquire)
                            releaseController = await acquire(active.Token).ConfigureAwait(false);
                        await stream.WriteAsync(_controller is null ? "HB03"u8.ToArray() :
                            _companionReady is null ? "HB04"u8.ToArray() : "HB05"u8.ToArray(),
                            handshakeTimeout.Token).ConfigureAwait(false);
                        active.Token.ThrowIfCancellationRequested();
                        _error = null;
                        _status = $"Connected to {client.Client.RemoteEndPoint}";
                        string address = (client.Client.RemoteEndPoint as IPEndPoint)?.Address.ToString() ?? "";
                        _connectedPhone = new(_devices.NameFor(device) ?? "HapticBridge Mobile", address);
                        _paired = true;
                        Authenticated?.Invoke();
                        await StreamAsync(captureSource, stream, active.Token).ConfigureAwait(false);
                    }
                    finally
                    {
                        lock (_sessionGate) { _activeDevice = null; _activeSession = null; }
                        _paired = false;
                        _connectedPhone = null;
                        Interlocked.Exchange(ref _hapticSentAt, 0);
                        if (releaseController is not null) await releaseController().ConfigureAwait(false);
                    }
                }
                catch (Exception error) when (!stop.IsCancellationRequested &&
                    error is IOException or AuthenticationException or OperationCanceledException or TimeoutException or
                    System.Runtime.InteropServices.COMException or NotSupportedException or SocketException or InvalidOperationException or UnauthorizedAccessException)
                {
                    _error = error.InnerException is { } cause ? $"{error.Message} {cause.Message}" : error.Message;
                }
            }
        }
        catch (OperationCanceledException) when (stop.IsCancellationRequested) { }
        catch (SocketException) when (stop.IsCancellationRequested) { }
        catch (ObjectDisposedException) when (stop.IsCancellationRequested) { }
        catch (IOException) when (stop.IsCancellationRequested) { }
        catch (Exception error)
        {
            _error = error.Message;
            _status = "Error";
            throw;
        }
        finally { if (stop.IsCancellationRequested) _status = "Stopped"; }
    }

    private readonly byte[] _pairingToken;
    public string PairingToken => Convert.ToHexString(_pairingToken);

    internal static short QuantizeFloat(float sample) => float.IsFinite(sample)
        ? (short)Math.Clamp((int)Math.Round(Math.Clamp(sample, -1, 1) * 32768), -32768, 32767)
        : (short)0;

    private async Task StreamAsync(Func<HapticPcmHandler, CancellationToken, Task> captureSource, SslStream stream, CancellationToken stop)
    {
        using var session = CancellationTokenSource.CreateLinkedTokenSource(stop);
        var queue = Channel.CreateBounded<byte[]>(new BoundedChannelOptions(4)
        {
            SingleReader = DiagnosticCues is null,
            SingleWriter = DiagnosticCues is null,
            FullMode = BoundedChannelFullMode.DropOldest
        });
        long sequence = 0;
        var clock = Stopwatch.StartNew();
        var pending = new byte[960];
        int used = 0;
        HapticPcmHandler onPacket = (format, packet, bytes) =>
        {
            if (format.SampleRate != 48000 || format.BitsPerSample is not (16 or 32) ||
                (format.Encoding != WasapiSampleEncoding.Pcm && format.Encoding != WasapiSampleEncoding.Float))
                throw new NotSupportedException("The haptic capture format is unsupported.");
            if ((packet.Flags & WasapiCaptureFlags.Discontinuity) != 0 && sequence != 0)
            {
                used = 0;
                sequence++;
            }
            int sourceBytes = format.BitsPerSample / 8;
            for (int offset = 0; offset < bytes.Length; offset += sourceBytes)
            {
                short value;
                if (format.Encoding == WasapiSampleEncoding.Float)
                {
                    value = QuantizeFloat(BinaryPrimitives.ReadSingleLittleEndian(bytes[offset..]));
                }
                else value = BinaryPrimitives.ReadInt16LittleEndian(bytes[offset..]);
                BinaryPrimitives.WriteInt16LittleEndian(pending.AsSpan(used), value);
                used += 2;
                if (used != pending.Length) continue;
                byte[] frame = new byte[976];
                BinaryPrimitives.WriteInt64BigEndian(frame, sequence++);
                BinaryPrimitives.WriteInt64BigEndian(frame.AsSpan(8), clock.ElapsedMilliseconds);
                pending.CopyTo(frame, 16);
                queue.Writer.TryWrite(frame);
                used = 0;
            }
        };
        var hapticGate = new object();
        bool diagnosticsOwnOutput = false;
        Task capture = DiagnosticCues is null ? captureSource(onPacket, session.Token) :
            captureSource((format, packet, bytes) =>
            {
                lock (hapticGate)
                    if (!diagnosticsOwnOutput) onPacket(format, packet, bytes);
            }, session.Token);
        Task? diagnostic = DiagnosticCues?.RunAsync((format, packet, bytes) =>
        {
            lock (hapticGate)
                if (diagnosticsOwnOutput) onPacket(format, packet, bytes);
        }, session.Token, owns =>
        {
            lock (hapticGate)
            {
                diagnosticsOwnOutput = owns;
                used = 0;
                while (queue.Reader.TryRead(out _)) { }
            }
        });
        var audioFrames = Channel.CreateBounded<byte[]>(new BoundedChannelOptions(4)
        {
            SingleReader = true, SingleWriter = true, FullMode = BoundedChannelFullMode.DropOldest
        });
        Task? listening = _companionReady is not null && (ListeningEndpoint is not null || TestListeningCapture is not null)
            ? CaptureListeningAsync() : null;
        Task? sender = null;
        Task? input = null;
        try
        {
            sender = SendAsync();
            if (_controller is { } controller)
                input = WirelessControllerReader.RunAsync(stream, controller, session.Token, _companionReady is not null);
            Task completed = await Task.WhenAny(capture, sender, input ?? capture).ConfigureAwait(false);
            await completed.ConfigureAwait(false);
        }
        finally
        {
            session.Cancel();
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
                        if (listening is not null) await listening.ConfigureAwait(false);
                        try { if (diagnostic is not null) await diagnostic.ConfigureAwait(false); }
                        catch (OperationCanceledException) when (session.IsCancellationRequested) { }
                    }
                }
            }
        }

        async Task CaptureListeningAsync()
        {
            var audio = new WasapiHapticCapture();
            byte[] packet = NewAudioPacket();
            int offset = 16;
            _listeningError = null;
            try
            {
                if (TestListeningCapture is { } synthetic)
                    await synthetic(Copy, session.Token).ConfigureAwait(false);
                else
                    await audio.StartStereoAsync(ListeningEndpoint!, Copy, session.Token).ConfigureAwait(false);
            }
            catch (OperationCanceledException) when (session.IsCancellationRequested) { }
            catch (Exception error) when (error is IOException or NotSupportedException or ArgumentException or
                InvalidOperationException or System.Runtime.InteropServices.COMException)
            { _listeningError = error.Message; }

            void Copy(HapticPcmFormat format, HapticPcmPacket info, ReadOnlySpan<byte> stereo)
            {
                if ((info.Flags & WasapiCaptureFlags.Discontinuity) != 0) offset = 16;
                int width = format.BitsPerSample / 8;
                for (int i = 0; i < stereo.Length; i += width)
                {
                    short sample = format.Encoding == WasapiSampleEncoding.Float
                        ? QuantizeFloat(BinaryPrimitives.ReadSingleLittleEndian(stereo[i..]))
                        : BinaryPrimitives.ReadInt16LittleEndian(stereo[i..]);
                    BinaryPrimitives.WriteInt16LittleEndian(packet.AsSpan(offset), sample);
                    offset += 2;
                    if (offset != packet.Length) continue;
                    BinaryPrimitives.WriteInt64BigEndian(packet.AsSpan(8), clock.ElapsedMilliseconds);
                    audioFrames.Writer.TryWrite(packet);
                    packet = NewAudioPacket();
                    offset = 16;
                }
            }
        }

        async Task SendAsync()
        {
            byte[] idle = new byte[976];
            byte[] readiness = new byte[976];
            BinaryPrimitives.WriteInt64BigEndian(readiness, -2);
            bool? ready = null;
            long lastHaptic = -100;
            BinaryPrimitives.WriteInt64BigEndian(idle, -1);
            while (!session.IsCancellationRequested)
            {
                bool? current = _companionReady?.Invoke();
                if (current.HasValue && current != ready)
                {
                    ready = current;
                    readiness[16] = ready.Value ? (byte)1 : (byte)0;
                    await WriteAsync(readiness).ConfigureAwait(false);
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
                try { await stream.WriteAsync(frame, deadline.Token).ConfigureAwait(false); }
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
        for (int i = 16; i < packet.Length; i += 4)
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
        _stop.Cancel();
        _listener.Stop();
        try
        {
            if (_run is not null) await _run.ConfigureAwait(false);
            if (_discovery is not null) await _discovery.ConfigureAwait(false);
        }
        finally
        {
            CryptographicOperations.ZeroMemory(_pairingToken);
            _certificate.Dispose();
            _stop.Dispose();
        }
    }
}
