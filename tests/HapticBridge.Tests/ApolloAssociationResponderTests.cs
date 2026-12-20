using System.Net;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Integrations.Apollo;
using HapticBridge.UI;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class ApolloAssociationResponderTests
{
    [TestMethod]
    public async Task LiveInstalledHostIdentity()
    {
        if (Environment.GetEnvironmentVariable("HB_LIVE_APOLLO") != "1") Assert.Inconclusive("Opt-in live host");
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(12));
        var client = new ApolloHostClient(new ApolloIntegration());
        var identity = await client.ReadLocalIdentityAsync(timeout.Token);
        Assert.IsNotNull(identity);
        Assert.AreEqual(64, identity.CertificatePin.Length);
        using var socket = new System.Net.Sockets.TcpClient();
        await socket.ConnectAsync(IPAddress.Loopback, 47984, timeout.Token);
        using var tls = new System.Net.Security.SslStream(socket.GetStream(), false,
            (_, certificate, _, _) => certificate != null &&
                certificate.GetCertHashString(HashAlgorithmName.SHA256).Equals(identity.CertificatePin,
                    StringComparison.OrdinalIgnoreCase));
        await tls.AuthenticateAsClientAsync(new System.Net.Security.SslClientAuthenticationOptions
            { TargetHost = "localhost" }, timeout.Token);
        using var request = new CancellationTokenSource(TimeSpan.FromSeconds(3));
        await using var server = NewServer();
        var response = await ApolloAssociationResponder.RespondAsync(server, client.ReadLocalIdentityAsync,
            identity.Uuid, identity.CertificatePin, request.Token);
        Assert.AreEqual(WirelessAssociationStatus.Success, response.Status);
    }

    private const string Uuid = "e44d8eab-3192-47d4-bfca-68c150f4f457";
    private const string Pin = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";

    [TestMethod]
    public async Task ResponderSignsOnlyTheMatchingLocalApolloIdentity()
    {
        await using var server = NewServer();
        var local = new ApolloHostIdentity(Uuid, Pin);
        var accepted = await ApolloAssociationResponder.RespondAsync(server, _ => Task.FromResult<ApolloHostIdentity?>(local),
            Uuid, Pin.ToUpperInvariant(), CancellationToken.None);
        Assert.AreEqual(WirelessAssociationStatus.Success, accepted.Status);
        Assert.IsNotNull(accepted.Proof);
        string[] lines = accepted.Proof!.Split('\n');
        Assert.AreEqual("HBAP1", lines[0]);
        Assert.AreEqual(Uuid, lines[1]);
        Assert.AreEqual(Pin, lines[2]);
        using var certificate = X509CertificateLoader.LoadCertificate(Convert.FromBase64String(lines[3]));
        Assert.AreEqual(server.Fingerprint, Convert.ToHexString(certificate.GetCertHash(HashAlgorithmName.SHA256)));

        var wrongUuid = await ApolloAssociationResponder.RespondAsync(server,
            _ => Task.FromResult<ApolloHostIdentity?>(local),
            "9cf5d5ca-fbad-491e-a5ca-95f7c66c8c53", Pin, CancellationToken.None);
        Assert.AreEqual(WirelessAssociationStatus.IdentityMismatch, wrongUuid.Status);
        Assert.IsNull(wrongUuid.Proof);

        var wrongPin = await ApolloAssociationResponder.RespondAsync(server,
            _ => Task.FromResult<ApolloHostIdentity?>(local), Uuid,
            "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff", CancellationToken.None);
        Assert.AreEqual(WirelessAssociationStatus.IdentityMismatch, wrongPin.Status);
        Assert.IsNull(wrongPin.Proof);

        var unavailable = await ApolloAssociationResponder.RespondAsync(server,
            _ => Task.FromResult<ApolloHostIdentity?>(null), Uuid, Pin, CancellationToken.None);
        Assert.AreEqual(WirelessAssociationStatus.HostUnavailable, unavailable.Status);
        Assert.IsNull(unavailable.Proof);
    }

    private static WirelessHapticServer NewServer() => new(IPAddress.Loopback, 0,
        (_, stop) => Task.Delay(Timeout.Infinite, stop));
}
