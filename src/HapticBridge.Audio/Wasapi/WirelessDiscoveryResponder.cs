using System.Net;
using System.Net.Sockets;
using System.Text;

namespace HapticBridge.Audio.Wasapi;

public enum DiscoveryState { Starting, Listening, Retrying, Stopped }
public sealed record WirelessDiscoveryHealth(DiscoveryState State, string? Error = null);

/// <summary>Unsigned local advertisements only. The separate pinned TLS listener still authenticates phones.</summary>
internal sealed class WirelessDiscoveryResponder
{
    private readonly IPAddress _bindAddress, _replyAddress;
    private readonly int _port;
    private readonly byte[] _legacy, _identified;
    private readonly Func<IPAddress, bool> _isLocal;
    private readonly Func<UdpClient, ReadOnlyMemory<byte>, IPEndPoint, CancellationToken, ValueTask<int>> _send;
    private readonly TimeSpan _minimumRetry, _maximumRetry;
    private volatile WirelessDiscoveryHealth _health = new(DiscoveryState.Starting);
    public WirelessDiscoveryHealth Health => _health;

    internal WirelessDiscoveryResponder(IPAddress bindAddress, IPAddress replyAddress, int port,
            string fingerprint, string hostName, Func<IPAddress, bool> isLocal,
            Func<UdpClient, ReadOnlyMemory<byte>, IPEndPoint, CancellationToken, ValueTask<int>>? send = null,
            TimeSpan? minimumRetry = null, TimeSpan? maximumRetry = null)
    {
        _bindAddress = bindAddress; _replyAddress = replyAddress; _port = port;
        _legacy = Encoding.UTF8.GetBytes("HB HERE " + hostName);
        _identified = Encoding.UTF8.GetBytes($"HB HERE2 {fingerprint} {hostName}");
        _isLocal = isLocal;
        _send = send ?? ((socket, payload, endpoint, stop) => socket.SendAsync(payload, endpoint, stop));
        _minimumRetry = minimumRetry ?? TimeSpan.FromSeconds(1);
        _maximumRetry = maximumRetry ?? TimeSpan.FromSeconds(8);
    }

    internal async Task RunAsync(CancellationToken stop)
    {
        var retry = _minimumRetry;
        try
        {
            while (!stop.IsCancellationRequested)
            {
                try
                {
                    using var receiver = new UdpClient(new IPEndPoint(_bindAddress, _port));
                    using var boundReply = _replyAddress.Equals(IPAddress.Any) ? null : new UdpClient(new IPEndPoint(_replyAddress, 0));
                    UdpClient reply = boundReply ?? receiver;
                    _health = new(DiscoveryState.Listening);
                    while (!stop.IsCancellationRequested)
                    {
                        var request = await receiver.ReceiveAsync(stop).ConfigureAwait(false);
                        // Receiving a packet demonstrates the rebound socket is working.
                        retry = _minimumRetry;
                        if (!_isLocal(request.RemoteEndPoint.Address)) continue;
                        byte[]? payload = request.Buffer.AsSpan().SequenceEqual("HB DISCOVER"u8) ? _legacy
                            : request.Buffer.AsSpan().SequenceEqual("HB DISCOVER2"u8) ? _identified : null;
                        if (payload is null) continue;
                        try
                        {
                            await _send(reply, payload, request.RemoteEndPoint, stop).ConfigureAwait(false);
                            if (_health.Error is not null) _health = new(DiscoveryState.Listening);
                        }
                        catch (SocketException error) when (!stop.IsCancellationRequested)
                        {
                            // A single unreachable peer/interface response must not kill discovery for every other device.
                            _health = new(DiscoveryState.Listening, "Could not send a discovery reply; still listening.");
                            System.Diagnostics.Trace.TraceWarning("HapticBridge discovery reply: {0}", error.SocketErrorCode);
                        }
                    }
                }
                catch (SocketException error) when (!stop.IsCancellationRequested)
                {
                    _health = new(DiscoveryState.Retrying, $"Discovery socket unavailable ({error.SocketErrorCode}); retrying.");
                    System.Diagnostics.Trace.TraceWarning("HapticBridge discovery: {0}; retrying", error.SocketErrorCode);
                    await Task.Delay(retry, stop).ConfigureAwait(false);
                    retry = TimeSpan.FromTicks(Math.Min(_maximumRetry.Ticks, retry.Ticks * 2));
                }
            }
        }
        catch (OperationCanceledException) when (stop.IsCancellationRequested) { }
        catch (SocketException) when (stop.IsCancellationRequested) { }
        finally { _health = new(DiscoveryState.Stopped); }
    }
}