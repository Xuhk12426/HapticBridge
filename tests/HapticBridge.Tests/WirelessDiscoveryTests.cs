using System.Net;
using System.Net.Security;
using System.Net.Sockets;
using System.Security.Authentication;
using System.Security.Cryptography;
using System.Text;
using HapticBridge.Audio.Wasapi;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class WirelessDiscoveryTests
{
    private static UdpClient Occupy(out int port)
    {
        var socket = new UdpClient(AddressFamily.InterNetwork);
        socket.Client.ExclusiveAddressUse = true;
        socket.Client.Bind(new IPEndPoint(IPAddress.Loopback, 0));
        port = ((IPEndPoint)socket.Client.LocalEndPoint!).Port;
        return socket;
    }

    private static async Task WaitFor(Func<bool> condition, CancellationToken token)
    {
        while (!condition()) await Task.Delay(20, token);
    }

    private static async Task VerifyPinnedTcp(WirelessHapticServer server, CancellationToken token)
    {
        using var tcp = new TcpClient(AddressFamily.InterNetwork);
        await tcp.ConnectAsync(IPAddress.Loopback, server.BoundPort, token);
        using var tls = new SslStream(tcp.GetStream(), false, (_, certificate, _, _) => certificate is not null &&
            Convert.ToHexString(SHA256.HashData(certificate.GetRawCertData())).Equals(server.Fingerprint, StringComparison.OrdinalIgnoreCase));
        var protocol = new SslApplicationProtocol("hb-route-probe-1");
        await tls.AuthenticateAsClientAsync(new SslClientAuthenticationOptions
        {
            TargetHost = "localhost", EnabledSslProtocols = SslProtocols.Tls12,
            ApplicationProtocols = [protocol]
        }, token);
        Assert.AreEqual(protocol, tls.NegotiatedApplicationProtocol);
        await tls.WriteAsync(Convert.FromHexString(server.PairingToken), token);
        byte[] reply = new byte[4];
        await tls.ReadExactlyAsync(reply, token);
        CollectionAssert.AreEqual("HBPR"u8.ToArray(), reply, "Discovery is not authorization; pinned TLS still works independently.");
    }

    [TestMethod]
    public async Task UdpBindAndSingleReplyFailureRecoverWithoutReplacingPinnedTcpListener()
    {
        using var occupied = Occupy(out int port);
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(12));
        var stop = timeout.Token;
        int fail = 1;
        WirelessDiscoveryResponder? responder = null;
        await using var server = new WirelessHapticServer(IPAddress.Loopback, 0, (_, ct) => Task.Delay(Timeout.Infinite, ct))
        {
            DiscoveryFactory = fingerprint => responder = new WirelessDiscoveryResponder(IPAddress.Loopback, IPAddress.Any,
                port, fingerprint, "Alpha6-Fixture", IPAddress.IsLoopback,
                (socket, payload, peer, ct) => Interlocked.Exchange(ref fail, 0) == 1
                    ? ValueTask.FromException<int>(new SocketException((int)SocketError.HostUnreachable))
                    : socket.SendAsync(payload, peer, ct), TimeSpan.FromMilliseconds(50), TimeSpan.FromMilliseconds(200))
        };
        _ = server.StartAsync(() => new(), _ => { }, () => true);
        var fingerprint = server.Fingerprint;
        await WaitFor(() => server.DiscoveryHealth?.State == DiscoveryState.Retrying, stop);
        Assert.IsTrue(server.AcceptingConnections);
        Assert.IsNotNull(server.DiscoveryHealth!.Error);
        await VerifyPinnedTcp(server, stop);
        occupied.Dispose();
        await WaitFor(() => server.DiscoveryHealth?.State == DiscoveryState.Listening, stop);
        using var mobile = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0));
        var endpoint = new IPEndPoint(IPAddress.Loopback, port);
        await mobile.SendAsync("HB DISCOVER2"u8.ToArray(), endpoint, stop);
        await WaitFor(() => server.DiscoveryHealth?.Error is not null, stop);
        Assert.AreEqual(DiscoveryState.Listening, server.DiscoveryHealth!.State, "An isolated reply error must not stop discovery.");
        await mobile.SendAsync("HB DISCOVER2"u8.ToArray(), endpoint, stop);
        var reply = await mobile.ReceiveAsync(stop);
        Assert.AreEqual($"HB HERE2 {fingerprint} Alpha6-Fixture", Encoding.UTF8.GetString(reply.Buffer));
        await WaitFor(() => server.DiscoveryHealth?.Error is null, stop);
        Assert.AreEqual(fingerprint, server.Fingerprint);
        Assert.IsTrue(server.AcceptingConnections);
        await VerifyPinnedTcp(server, stop);
        await server.DisposeAsync();
        Assert.IsFalse(server.AcceptingConnections);
        Assert.AreEqual(DiscoveryState.Stopped, responder!.Health.State);
        using var available = new UdpClient(new IPEndPoint(IPAddress.Loopback, port));
    }

    [TestMethod]
    public async Task CancellationDuringPortConflictCannotResurrectDiscovery()
    {
        using var occupied = Occupy(out int port);
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(5));
        using var stop = CancellationTokenSource.CreateLinkedTokenSource(timeout.Token);
        var responder = new WirelessDiscoveryResponder(IPAddress.Loopback, IPAddress.Any, port,
            new string('A', 64), "Alpha6-Fixture", IPAddress.IsLoopback,
            minimumRetry: TimeSpan.FromMilliseconds(100), maximumRetry: TimeSpan.FromMilliseconds(200));
        Task work = responder.RunAsync(stop.Token);
        await WaitFor(() => responder.Health.State == DiscoveryState.Retrying, timeout.Token);
        stop.Cancel();
        await work.WaitAsync(timeout.Token);
        occupied.Dispose();
        Assert.AreEqual(DiscoveryState.Stopped, responder.Health.State);
        using var available = new UdpClient(new IPEndPoint(IPAddress.Loopback, port));
        await Task.Delay(300, timeout.Token);
        Assert.AreEqual(DiscoveryState.Stopped, responder.Health.State);
    }
}