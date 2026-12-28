using System.Buffers.Binary;
using System.Text;

namespace HapticBridge.Audio.Wasapi;

internal sealed record WirelessGameControlRequest(long Revision, string GameId, double Strength, bool UniversalSpatial, bool Launch);

internal static class WirelessGameControl
{
    internal const byte Flag = 64;
    private static ReadOnlySpan<byte> Magic => "HBG1"u8;
    internal const int MaxBytes = 4 + 8 + 1 + 80 + 1 + 8 + 1;

    internal static WirelessGameControlRequest Parse(ReadOnlySpan<byte> payload)
    {
        if (payload.Length < 23 || payload.Length > MaxBytes || !payload[..4].SequenceEqual(Magic))
            throw new InvalidDataException("Invalid companion game control header.");
        long revision = BinaryPrimitives.ReadInt64BigEndian(payload[4..]);
        int idLength = payload[12];
        if (revision < 0 || idLength is < 1 or > 80 || payload.Length != 23 + idLength)
            throw new InvalidDataException("Invalid companion game control length or revision.");
        string gameId;
        try { gameId = new UTF8Encoding(false, true).GetString(payload.Slice(13, idLength)); }
        catch (DecoderFallbackException error) { throw new InvalidDataException("Invalid game ID encoding.", error); }
        byte action = payload[13 + idLength];
        double strength = BitConverter.Int64BitsToDouble(BinaryPrimitives.ReadInt64BigEndian(payload.Slice(14 + idLength, 8)));
        byte flags = payload[^1];
        if (flags > 1 || action > 1 || !double.IsFinite(strength) || strength is < 0 or > 1 ||
            gameId.Any(char.IsControl) || gameId.Contains('/') || gameId.Contains('\\'))
            throw new InvalidDataException("Invalid companion game control values.");
        return new(revision, gameId, strength, flags == 1, action == 1);
    }

    internal static byte[] Encode(long revision, string gameId, double strength, bool universalSpatial, bool launch = false)
    {
        if (revision < 0 || string.IsNullOrEmpty(gameId) || Encoding.UTF8.GetByteCount(gameId) is < 1 or > 80 ||
            !double.IsFinite(strength) || strength is < 0 or > 1) throw new ArgumentOutOfRangeException();
        byte[] id = Encoding.UTF8.GetBytes(gameId);
        byte[] payload = new byte[23 + id.Length];
        Magic.CopyTo(payload);
        BinaryPrimitives.WriteInt64BigEndian(payload.AsSpan(4), revision);
        payload[12] = checked((byte)id.Length);
        id.CopyTo(payload, 13);
        payload[13 + id.Length] = launch ? (byte)1 : (byte)0;
        BinaryPrimitives.WriteInt64BigEndian(payload.AsSpan(14 + id.Length), BitConverter.DoubleToInt64Bits(strength));
        payload[^1] = universalSpatial ? (byte)1 : (byte)0;
        return payload;
    }
}
