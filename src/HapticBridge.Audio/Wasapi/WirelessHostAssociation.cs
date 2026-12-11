using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Text.RegularExpressions;

namespace HapticBridge.Audio.Wasapi;

public enum WirelessAssociationStatus : byte
{
    Success = 0,
    Unsupported = 1,
    HostUnavailable = 2,
    IdentityMismatch = 3,
    InvalidRequest = 4,
    Busy = 5
}

public sealed record WirelessAssociationResponse(WirelessAssociationStatus Status, string? Proof = null);

internal sealed record WirelessAssociationRequest(byte[] Id, string ApolloUuid, string ApolloPin);

/// <summary>Versioned association messages carried only by the pinned, paired controller stream.</summary>
internal static partial class WirelessHostAssociation
{
    internal const int RequestFlag = 64;
    internal const int RequestBytes = 122;
    internal const int MaximumProofBytes = 4096;
    private const int FrameBytes = 976;
    private const int ResponseHeaderBytes = 25;
    private const int ResponseChunkBytes = 960 - ResponseHeaderBytes;

    [GeneratedRegex("^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$", RegexOptions.CultureInvariant)]
    private static partial Regex UuidPattern();

    [GeneratedRegex("^[0-9a-f]{64}$", RegexOptions.CultureInvariant)]
    private static partial Regex PinPattern();

    internal static WirelessAssociationRequest ParseRequest(ReadOnlySpan<byte> bytes)
    {
        if (bytes.Length != RequestBytes || !bytes[..4].SequenceEqual("HBAR"u8) || bytes[4] != 1 || bytes[5] != 1)
            throw new InvalidDataException("Invalid wireless association request.");
        byte[] id = bytes.Slice(6, 16).ToArray();
        if (id.All(value => value == 0)) throw new InvalidDataException("Invalid wireless association request ID.");
        string uuid = Encoding.ASCII.GetString(bytes.Slice(22, 36));
        string pin = Encoding.ASCII.GetString(bytes.Slice(58, 64));
        if (!UuidPattern().IsMatch(uuid) || !PinPattern().IsMatch(pin) ||
            !Guid.TryParseExact(uuid, "D", out _))
            throw new InvalidDataException("Invalid Apollo identity in wireless association request.");
        return new(id, uuid, pin);
    }

    internal static string CreateProof(X509Certificate2 hostCertificate, string apolloUuid, string apolloPin)
    {
        string uuid = Guid.TryParse(apolloUuid, out var parsed)
            ? parsed.ToString("D").ToLowerInvariant() : throw new ArgumentException("Invalid Apollo UUID.", nameof(apolloUuid));
        string pin = apolloPin.ToLowerInvariant();
        if (!PinPattern().IsMatch(pin)) throw new ArgumentException("Invalid Apollo certificate pin.", nameof(apolloPin));
        if (!hostCertificate.HasPrivateKey || DateTime.UtcNow < hostCertificate.NotBefore.ToUniversalTime() ||
            DateTime.UtcNow > hostCertificate.NotAfter.ToUniversalTime())
            throw new CryptographicException("The HapticBridge signing identity is unavailable or expired.");

        string body = $"HBAP1\n{uuid}\n{pin}\n";
        byte[] signature;
        using (RSA key = hostCertificate.GetRSAPrivateKey() ??
               throw new CryptographicException("The HapticBridge signing key is unavailable."))
            signature = key.SignData(Encoding.ASCII.GetBytes(body), HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
        string proof = body + Convert.ToBase64String(hostCertificate.RawData) + "\n" +
            Convert.ToBase64String(signature) + "\n";
        if (Encoding.ASCII.GetByteCount(proof) > MaximumProofBytes)
            throw new CryptographicException("The host association exceeds its size limit.");
        return proof;
    }

    internal static byte[][] CreateResponseFrames(WirelessAssociationRequest request,
        WirelessAssociationResponse response, long timestamp)
    {
        WirelessAssociationStatus status = Enum.IsDefined(response.Status)
            ? response.Status : WirelessAssociationStatus.HostUnavailable;
        byte[] proof = [];
        if (status == WirelessAssociationStatus.Success)
        {
            if (string.IsNullOrEmpty(response.Proof)) status = WirelessAssociationStatus.HostUnavailable;
            else
            {
                if (response.Proof.Any(character => character > 0x7f))
                    status = WirelessAssociationStatus.HostUnavailable;
                else proof = Encoding.ASCII.GetBytes(response.Proof);
                if (proof.Length is 0 or > MaximumProofBytes) status = WirelessAssociationStatus.HostUnavailable;
            }
        }
        if (status != WirelessAssociationStatus.Success) proof = [];

        int count = Math.Max(1, (proof.Length + ResponseChunkBytes - 1) / ResponseChunkBytes);
        var frames = new byte[count][];
        for (int index = 0, offset = 0; index < count; index++)
        {
            int chunk = Math.Min(ResponseChunkBytes, proof.Length - offset);
            byte[] frame = new byte[FrameBytes];
            BinaryPrimitives.WriteInt64BigEndian(frame, -5);
            BinaryPrimitives.WriteInt64BigEndian(frame.AsSpan(8), timestamp);
            Span<byte> payload = frame.AsSpan(16, 960);
            "HBAR"u8.CopyTo(payload);
            payload[4] = (byte)status;
            request.Id.CopyTo(payload[5..21]);
            BinaryPrimitives.WriteUInt16BigEndian(payload[21..], checked((ushort)proof.Length));
            BinaryPrimitives.WriteUInt16BigEndian(payload[23..], checked((ushort)offset));
            if (chunk > 0) proof.AsSpan(offset, chunk).CopyTo(payload[ResponseHeaderBytes..]);
            frames[index] = frame;
            offset += chunk;
        }
        return frames;
    }
}

/// <summary>Bounded duplicate-request protection shared by authenticated association sessions.</summary>
internal sealed class WirelessAssociationReplayGuard(int capacity = 4096)
{
    private readonly object _gate = new();
    private readonly HashSet<string> _ids = new(StringComparer.Ordinal);
    private readonly Queue<string> _order = new();

    internal bool TryAccept(ReadOnlySpan<byte> id)
    {
        if (id.Length != 16 || id.IndexOfAnyExcept((byte)0) < 0 || capacity < 1) return false;
        string key = Convert.ToHexString(id);
        lock (_gate)
        {
            if (!_ids.Add(key)) return false;
            _order.Enqueue(key);
            if (_order.Count > capacity) _ids.Remove(_order.Dequeue());
            return true;
        }
    }
}
