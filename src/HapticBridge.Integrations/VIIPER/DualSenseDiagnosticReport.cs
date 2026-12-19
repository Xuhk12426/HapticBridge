using System.Buffers.Binary;

namespace HapticBridge.Integrations.VIIPER;

public readonly record struct DiagnosticTouch(bool Active, byte Id, ushort X, ushort Y);
public readonly record struct DiagnosticAxes(short X, short Y, short Z);

public readonly record struct DualSenseDiagnosticReport(uint Buttons, byte Hat, byte LeftX, byte LeftY,
    byte RightX, byte RightY, byte LeftTrigger, byte RightTrigger, DiagnosticTouch First, DiagnosticTouch Second,
    DiagnosticAxes Gyroscope, DiagnosticAxes Accelerometer)
{
    public static DualSenseDiagnosticReport Neutral => new(0, 8, 128, 128, 128, 128, 0, 0, default, default, default, default);

    // Standard DualSense USB report 0x01, including the report ID. Raw motion counts
    // are retained so they can be compared with the companion's VIIPER reports.
    internal static bool TryReadUsb(ReadOnlySpan<byte> report, out DualSenseDiagnosticReport state)
    {
        state = default;
        if (report.Length != 64 || report[0] != 1 || (report[8] & 15) > 8) return false;
        var first = ReadUsbTouch(report[33..]);
        var second = ReadUsbTouch(report[37..]);
        if ((first.Active && (first.X >= 1920 || first.Y >= 1080)) ||
            (second.Active && (second.X >= 1920 || second.Y >= 1080))) return false;
        state = new((uint)((report[8] & 240) | report[9] << 8 | (report[10] & 7) << 16),
            (byte)(report[8] & 15), report[1], report[2], report[3], report[4], report[5], report[6],
            first, second, ReadAxes(report[16..]), ReadAxes(report[22..]));
        return true;
    }

    internal static DiagnosticAxes ReadAxes(ReadOnlySpan<byte> data) => new(
        BinaryPrimitives.ReadInt16LittleEndian(data), BinaryPrimitives.ReadInt16LittleEndian(data[2..]),
        BinaryPrimitives.ReadInt16LittleEndian(data[4..]));

    private static DiagnosticTouch ReadUsbTouch(ReadOnlySpan<byte> data) =>
        new((data[0] & 128) == 0, (byte)(data[0] & 127), (ushort)(data[1] | (data[2] & 15) << 8),
            (ushort)((data[2] >> 4) | data[3] << 4));
}
