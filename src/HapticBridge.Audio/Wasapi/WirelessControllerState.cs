using System.Buffers.Binary;
using System.Diagnostics;

namespace HapticBridge.Audio.Wasapi;

public readonly record struct WirelessTouch(ushort X, ushort Y, byte Id, bool Active);
public readonly record struct WirelessMotion(short X, short Y, short Z);

public readonly record struct WirelessControllerState(bool Attached, ushort Buttons, byte Hat,
    byte LeftX, byte LeftY, byte RightX, byte RightY, byte LeftTrigger, byte RightTrigger)
{
    public byte SpecialButtons { get; init; }
    public bool PhysicalAttached { get; init; }
    public WirelessTouch Touch1 { get; init; }
    public WirelessTouch Touch2 { get; init; }
    public WirelessMotion Gyroscope { get; init; }
    public WirelessMotion Accelerometer { get; init; }
    public static WirelessControllerState Unavailable => new(false, 0, 8, 128, 128, 128, 128, 0, 0);
}

internal static class WirelessControllerReader
{
    internal static async Task RunAsync(Stream stream, Action<WirelessControllerState> apply, CancellationToken stop,
        bool companion = false)
    {
        byte[] frame = new byte[companion ? 42 : 20];
        long minimumOffset = long.MaxValue;
        uint previousTime = 0;
        uint expectedSequence = 0;
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(stop);
        var clock = Stopwatch.StartNew();
        try
        {
            while (true)
            {
                deadline.CancelAfter(350);
                await stream.ReadExactlyAsync(frame, deadline.Token).ConfigureAwait(false);
                uint sequence = BinaryPrimitives.ReadUInt32BigEndian(frame);
                uint sent = BinaryPrimitives.ReadUInt32BigEndian(frame.AsSpan(4));
                var state = new WirelessControllerState(frame[8] == 1,
                    BinaryPrimitives.ReadUInt16BigEndian(frame.AsSpan(10)), frame[9],
                    frame[12], frame[13], frame[14], frame[15], frame[16], frame[17]);
                if (companion)
                {
                    var touch1 = ReadTouch(frame.AsSpan(20));
                    var touch2 = ReadTouch(frame.AsSpan(25));
                    if (touch1.Active && touch2.Active && touch1.Id == touch2.Id)
                        throw new IOException("Duplicate touch contact.");
                    state = state with
                    {
                        SpecialButtons = frame[18], PhysicalAttached = frame[19] == 1, Touch1 = touch1, Touch2 = touch2,
                        Gyroscope = ReadMotion(frame.AsSpan(30)), Accelerometer = ReadMotion(frame.AsSpan(36))
                    };
                }
                if (sequence != expectedSequence++ || sent < previousTime || frame[8] > 1 ||
                    state.Hat > 8 || (state.Buttons & 15) != 0 ||
                    (frame[18] & (companion ? ~3 : 255)) != 0 || frame[19] > (companion ? 1 : 0) ||
                    (!state.Attached && state != WirelessControllerState.Unavailable))
                    throw new IOException("Invalid wireless controller report.");
                previousTime = sent;
                long offset = clock.ElapsedMilliseconds - sent;
                minimumOffset = Math.Min(minimumOffset, offset);
                if (offset - minimumOffset > 200)
                    throw new IOException("Wireless controller reports became stale.");
                apply(state);
            }
        }
        catch (OperationCanceledException) when (!stop.IsCancellationRequested)
        {
            throw new IOException("Wireless controller input timed out.");
        }
        finally
        {
            apply(WirelessControllerState.Unavailable);
        }
    }

    private static WirelessTouch ReadTouch(ReadOnlySpan<byte> bytes)
    {
        ushort x = BinaryPrimitives.ReadUInt16BigEndian(bytes);
        ushort y = BinaryPrimitives.ReadUInt16BigEndian(bytes[2..]);
        if (bytes[4] == 0 && x == 0 && y == 0) return default;
        if ((bytes[4] & 128) == 0 || x >= 1920 || y >= 1080)
            throw new IOException("Invalid touch contact.");
        return new(x, y, (byte)(bytes[4] & 127), true);
    }

    private static WirelessMotion ReadMotion(ReadOnlySpan<byte> bytes) =>
        new(BinaryPrimitives.ReadInt16BigEndian(bytes), BinaryPrimitives.ReadInt16BigEndian(bytes[2..]),
            BinaryPrimitives.ReadInt16BigEndian(bytes[4..]));
}
