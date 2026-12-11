using System.Buffers.Binary;
using System.IO;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using HapticBridge.Audio.Wasapi;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class WirelessAssociationTests
{
    private const string ApolloUuid = "e44d8eab-3192-47d4-bfca-68c150f4f457";
    private const string ApolloPin = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";

    [TestMethod]
    public void AssociationRequestHasBoundedCanonicalIdentityAndNonce()
    {
        byte[] encoded = Request(ApolloUuid, ApolloPin);
        var request = WirelessHostAssociation.ParseRequest(encoded);
        Assert.AreEqual(ApolloUuid, request.ApolloUuid);
        Assert.AreEqual(ApolloPin, request.ApolloPin);
        Assert.IsTrue(request.Id.Any(value => value != 0));

        encoded[4] = 2;
        Assert.ThrowsException<InvalidDataException>(() => WirelessHostAssociation.ParseRequest(encoded));
        encoded = Request(ApolloUuid, ApolloPin);
        encoded[22] = (byte)'E';
        Assert.ThrowsException<InvalidDataException>(() => WirelessHostAssociation.ParseRequest(encoded));
    }

    [TestMethod]
    public void AssociationRequestExtensionIsParsedOnlyOnNegotiatedProtocol()
    {
        byte[] request = Request(ApolloUuid, ApolloPin);
        byte[] record = new byte[42 + 1 + 2 + request.Length];
        record[9] = 8;
        record[12] = record[13] = record[14] = record[15] = 128;
        record[42] = WirelessHostAssociation.RequestFlag;
        BinaryPrimitives.WriteUInt16BigEndian(record.AsSpan(43), checked((ushort)request.Length));
        request.CopyTo(record, 45);
        using var stream = new MemoryStream(record);
        var received = new List<WirelessAssociationRequest>();
        var states = new List<WirelessControllerState>();

        Assert.ThrowsExceptionAsync<EndOfStreamException>(() => WirelessControllerReader.RunAsync(stream,
            states.Add, CancellationToken.None, companion: true, latency: new WirelessLatency(),
            associationRequest: received.Add, associationProtocol: true)).GetAwaiter().GetResult();

        Assert.AreEqual(1, received.Count);
        Assert.AreEqual(ApolloUuid, received[0].ApolloUuid);
        Assert.AreEqual(WirelessControllerState.Unavailable, states[0]);
    }

    [TestMethod]
    public void SignedAssociationResponseIsChunkedAndCorrelatedToRequest()
    {
        using RSA key = RSA.Create(2048);
        var requestCertificate = new CertificateRequest("CN=HapticBridge", key, HashAlgorithmName.SHA256,
            RSASignaturePadding.Pkcs1);
        using X509Certificate2 certificate = requestCertificate.CreateSelfSigned(
            DateTimeOffset.UtcNow.AddMinutes(-5), DateTimeOffset.UtcNow.AddHours(1));
        string proof = WirelessHostAssociation.CreateProof(certificate, ApolloUuid, ApolloPin);
        var request = WirelessHostAssociation.ParseRequest(Request(ApolloUuid, ApolloPin));

        byte[][] frames = WirelessHostAssociation.CreateResponseFrames(request,
            new WirelessAssociationResponse(WirelessAssociationStatus.Success, proof), 1234);
        Assert.IsTrue(frames.Length > 1, "The fixture must exercise response chunking.");
        using var assembled = new MemoryStream();
        for (int index = 0; index < frames.Length; index++)
        {
            byte[] frame = frames[index];
            Assert.AreEqual(-5, BinaryPrimitives.ReadInt64BigEndian(frame));
            Assert.AreEqual(1234, BinaryPrimitives.ReadInt64BigEndian(frame.AsSpan(8)));
            ReadOnlySpan<byte> payload = frame.AsSpan(16, 960);
            Assert.IsTrue(payload[..4].SequenceEqual("HBAR"u8));
            Assert.AreEqual((byte)WirelessAssociationStatus.Success, payload[4]);
            Assert.IsTrue(payload.Slice(5, 16).SequenceEqual(request.Id));
            Assert.AreEqual((ushort)System.Text.Encoding.ASCII.GetByteCount(proof),
                BinaryPrimitives.ReadUInt16BigEndian(payload[21..]));
            Assert.AreEqual((ushort)(index * (960 - 25)), BinaryPrimitives.ReadUInt16BigEndian(payload[23..]));
            int chunk = Math.Min(960 - 25, System.Text.Encoding.ASCII.GetByteCount(proof) - index * (960 - 25));
            assembled.Write(payload.Slice(25, chunk));
            Assert.IsTrue(payload[(25 + chunk)..].IndexOfAnyExcept((byte)0) < 0);
        }
        Assert.AreEqual(proof, System.Text.Encoding.ASCII.GetString(assembled.ToArray()));
    }

    [TestMethod]
    public void AssociationFailureResponseContainsNoProof()
    {
        var request = WirelessHostAssociation.ParseRequest(Request(ApolloUuid, ApolloPin));
        byte[][] frames = WirelessHostAssociation.CreateResponseFrames(request,
            new WirelessAssociationResponse(WirelessAssociationStatus.IdentityMismatch), 55);
        Assert.AreEqual(1, frames.Length);
        ReadOnlySpan<byte> payload = frames[0].AsSpan(16, 960);
        Assert.AreEqual((byte)WirelessAssociationStatus.IdentityMismatch, payload[4]);
        Assert.AreEqual((ushort)0, BinaryPrimitives.ReadUInt16BigEndian(payload[21..]));
        Assert.IsTrue(payload[25..].IndexOfAnyExcept((byte)0) < 0);
    }

    [TestMethod]
    public void AssociationReplayGuardRejectsDuplicatesAndBoundsItsWindow()
    {
        var guard = new WirelessAssociationReplayGuard(capacity: 2);
        byte[] first = Enumerable.Range(1, 16).Select(value => (byte)value).ToArray();
        byte[] second = Enumerable.Range(17, 16).Select(value => (byte)value).ToArray();
        byte[] third = Enumerable.Range(33, 16).Select(value => (byte)value).ToArray();

        Assert.IsTrue(guard.TryAccept(first));
        Assert.IsFalse(guard.TryAccept(first), "A request replay must be rejected.");
        Assert.IsTrue(guard.TryAccept(second));
        Assert.IsTrue(guard.TryAccept(third));
        Assert.IsTrue(guard.TryAccept(first), "The old ID should leave the bounded replay window.");
        Assert.IsFalse(guard.TryAccept(new byte[16]), "An all-zero request ID is invalid.");
    }

    private static byte[] Request(string uuid, string pin)
    {
        byte[] request = new byte[WirelessHostAssociation.RequestBytes];
        "HBAR"u8.CopyTo(request);
        request[4] = 1;
        request[5] = 1;
        RandomNumberGenerator.Fill(request.AsSpan(6, 16));
        System.Text.Encoding.ASCII.GetBytes(uuid).CopyTo(request, 22);
        System.Text.Encoding.ASCII.GetBytes(pin).CopyTo(request, 58);
        return request;
    }
}
