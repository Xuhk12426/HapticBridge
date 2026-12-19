using System.Buffers.Binary;
using System.Text;

namespace HapticBridge.Audio.Wasapi;

public enum ArtemisSessionStage { Standalone, Preparing, Streaming }

/// <summary>An authenticated, change-only description of the Android physical controller.</summary>
public sealed record WirelessControllerMetadata(bool Attached, bool InputReady, bool HyperSenseSupported,
    bool HapticsInitialized, int Strength, ArtemisSessionStage Artemis, ushort? VendorId, ushort? ProductId,
    string? Manufacturer, string? Model, string? Connection, string? Renderer, string? Firmware)
{
    public bool SensaHdSupported { get; init; }
    public bool SensaHdInitialized { get; init; }

    internal const int MaxBytes = 512;
    private static readonly UTF8Encoding StrictUtf8 = new(false, true);

    internal static WirelessControllerMetadata Parse(ReadOnlySpan<byte> payload)
    {
        if (payload.Length is < 1 or > MaxBytes || payload[0] != 1) throw Invalid();
        payload = payload[1..];
        int flags = -1, strength = -1, stage = -1, sensa = 0;
        ushort? vid = null, pid = null;
        string? manufacturer = null, model = null, connection = null, renderer = null, firmware = null;
        Span<bool> seen = stackalloc bool[256];
        seen.Clear();
        while (payload.Length != 0)
        {
            if (payload.Length < 2) throw Invalid();
            int id = payload[0], length = payload[1];
            if (seen[id] || payload.Length < 2 + length) throw Invalid();
            seen[id] = true;
            var field = payload.Slice(2, length);
            switch (id)
            {
                case 1: flags = Byte(field, 15); break;
                case 2: strength = Byte(field, 100); break;
                case 3: stage = Byte(field, 2); break;
                case 4:
                    if (length != 4) throw Invalid();
                    vid = BinaryPrimitives.ReadUInt16BigEndian(field);
                    pid = BinaryPrimitives.ReadUInt16BigEndian(field[2..]);
                    break;
                case 10: manufacturer = Text(field); break;
                case 11: model = Text(field); break;
                case 12: connection = Text(field); break;
                case 13: renderer = Text(field); break;
                case 14: firmware = Text(field); break;
                case 15: sensa = Byte(field, 3); break;
            }
            payload = payload[(2 + length)..];
        }
        if (flags < 0 || strength < 0 || stage < 0 || ((flags & 1) == 0 && (flags != 0 ||
                vid.HasValue || manufacturer is not null || model is not null || connection is not null ||
                firmware is not null)) || ((flags & 8) != 0 && (flags & 4) == 0) ||
                sensa == 2 || (sensa != 0 && ((flags & 1) == 0 || (flags & 4) != 0))) throw Invalid();
        return new((flags & 1) != 0, (flags & 2) != 0, (flags & 4) != 0, (flags & 8) != 0,
            strength, (ArtemisSessionStage)stage, vid, pid, manufacturer, model, connection, renderer, firmware)
        {
            SensaHdSupported = (sensa & 1) != 0,
            SensaHdInitialized = (sensa & 2) != 0
        };
    }

    private static int Byte(ReadOnlySpan<byte> field, int maximum) =>
        field.Length == 1 && field[0] <= maximum ? field[0] : throw Invalid();

    private static string Text(ReadOnlySpan<byte> field)
    {
        if (field.Length is < 1 or > 96) throw Invalid();
        string value;
        try { value = StrictUtf8.GetString(field); }
        catch (DecoderFallbackException) { throw Invalid(); }
        if (string.IsNullOrWhiteSpace(value) || value.Any(char.IsControl)) throw Invalid();
        return value;
    }

    private static IOException Invalid() => new("Invalid Android controller metadata.");
}
