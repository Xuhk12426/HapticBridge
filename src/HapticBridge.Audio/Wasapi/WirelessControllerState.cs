using System.Buffers.Binary;
using System.Diagnostics;

namespace HapticBridge.Audio.Wasapi;

public readonly record struct WirelessTouch(ushort X, ushort Y, byte Id, bool Active);
public readonly record struct WirelessMotion(short X, short Y, short Z);

public readonly record struct WirelessControllerState(bool Attached, ushort Buttons, byte Hat,
    byte LeftX, byte LeftY, byte RightX, byte RightY, byte LeftTrigger, byte RightTrigger)
{
    public WirelessInputTiming? Timing { get; init; }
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
        bool companion = false, Action? firstReport = null, WirelessLatency? latency = null, WirelessClock sync = default,
        Action<WirelessControllerMetadata>? metadata = null,
        Action<WirelessAssociationRequest>? associationRequest = null, bool associationProtocol = false, Action<byte[]>? mobileEvent = null,
        bool gameControlProtocol = false, Action<WirelessGameControlRequest>? gameControlRequest = null)
    {
        int payload = companion ? 42 : 20;
        byte[] frame = new byte[payload + (latency is null ? 0 : 1)];
        byte[] extension = latency is null ? [] : new byte[WirelessLatency.Bytes];
        byte[] metadataBuffer = metadata is null ? [] : new byte[WirelessControllerMetadata.MaxBytes];
        byte[] metadataLength = metadata is null ? [] : new byte[2];
        long minimumOffset = long.MaxValue;
        long? staleSince = null;
        uint previousTime = 0;
        uint expectedSequence = 0;
        long lastGameRevision=-1;
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(stop);
        var clock = Stopwatch.StartNew();
        try
        {
            while (true)
            {
                deadline.CancelAfter(350);
                await stream.ReadExactlyAsync(frame, deadline.Token).ConfigureAwait(false);
                long received = latency is null ? 0 : await ReadTelemetryAsync(stream, frame[payload],
                    extension, latency, deadline.Token, metadata is not null, associationProtocol,
                    mobileEvent is not null, gameControlProtocol).ConfigureAwait(false);
                WirelessControllerMetadata? snapshot = null;
                if (metadata is not null && (frame[payload] & 32) != 0)
                    snapshot = await ReadMetadataAsync(stream, metadataLength, metadataBuffer, deadline.Token).ConfigureAwait(false);
                WirelessAssociationRequest? request = null;
                WirelessGameControlRequest? gameControl = null;
                if ((associationProtocol || gameControlProtocol) && (frame[payload] & WirelessHostAssociation.RequestFlag) != 0)
                {
                    // hb-controller-8 multiplexes one bounded command using the length's high bit.
                    byte[] prefix = new byte[2];
                    await stream.ReadExactlyAsync(prefix, deadline.Token).ConfigureAwait(false);
                    int length = BinaryPrimitives.ReadUInt16BigEndian(prefix);
                    if (gameControlProtocol && (length & 0x8000) != 0)
                        gameControl = await ReadGameControlRequestAsync(stream, length & 0x7fff, deadline.Token).ConfigureAwait(false);
                    else if (associationProtocol)
                        request = await ReadAssociationRequestAsync(stream, length, deadline.Token).ConfigureAwait(false);
                    else throw new IOException("Unsupported controller extension.");
                }
                if (mobileEvent is not null && (frame[payload] & 128) != 0)
                {
                    var entry = new byte[25];
                    await stream.ReadExactlyAsync(entry, deadline.Token).ConfigureAwait(false);
                    mobileEvent(entry);
                }
                // Receipt aggregation is local processing, outside the network deadline.
                deadline.CancelAfter(Timeout.Infinite);
                if (received != 0) latency!.CaptureHaptic(extension, sync);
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
                // Never replay delayed button presses. Brief Wi-Fi scans can queue
                // several valid reports before the next fresh sample arrives.
                if (offset - minimumOffset > 200)
                {
                    if (staleSince is null) apply(WirelessControllerState.Unavailable);
                    staleSince ??= clock.ElapsedMilliseconds;
                    if (clock.ElapsedMilliseconds - staleSince >= 1000)
                        throw new IOException("Wireless controller reports remained stale.");
                    if (snapshot is not null) metadata!(snapshot);
                    if (request is not null) associationRequest!(request);
                    // A stale controller packet must not launch a game
                    // later. Consume revision but do not apply its command.
                    if(gameControl is not null)lastGameRevision=Math.Max(lastGameRevision,gameControl.Revision);
                    continue;
                }
                staleSince = null;
                if (expectedSequence == 1) firstReport?.Invoke();
                if (received != 0 && latency!.Enabled(WirelessLatency.Input) && WirelessLatency.Read(extension, 4) != 0)
                {
                    state = state with { Timing = new WirelessInputTiming(latency!, latency!.Bound(sync), sequence,
                        WirelessLatency.Read(extension, 0), WirelessLatency.Read(extension, 1),
                        WirelessLatency.Read(extension, 2), WirelessLatency.Read(extension, 3),
                        WirelessLatency.Read(extension, 4), received, WirelessLatency.Now) };
                }
                apply(state);
                if (snapshot is not null) metadata!(snapshot);
                if (request is not null) associationRequest!(request);
                if (gameControl is not null && gameControl.Revision>lastGameRevision)
                {
                    lastGameRevision=gameControl.Revision;
                    gameControlRequest!(gameControl);
                }
            }
        }
        catch (OperationCanceledException) when (!stop.IsCancellationRequested)
        {
            throw new IOException($"Wireless controller input timed out after {expectedSequence} reports.");
        }
        finally
        {
            apply(WirelessControllerState.Unavailable);
        }
    }

    internal static async Task RunTelemetryAsync(Stream stream, WirelessLatency latency, WirelessClock sync, CancellationToken stop,
        Action<WirelessControllerMetadata>? metadata = null)
    {
        byte[] flag = new byte[1], extension = new byte[WirelessLatency.Bytes];
        byte[] metadataBuffer = metadata is null ? [] : new byte[WirelessControllerMetadata.MaxBytes];
        byte[] metadataLength = metadata is null ? [] : new byte[2];
        // A receive-only diagnostic channel does not impose a second liveness
        // deadline on the haptic sender. Session cancellation joins this reader.
        while (!stop.IsCancellationRequested)
        {
            await stream.ReadExactlyAsync(flag, stop).ConfigureAwait(false);
            if (await ReadTelemetryAsync(stream, flag[0], extension, latency, stop, metadata is not null).ConfigureAwait(false) != 0)
                latency.CaptureHaptic(extension, sync);
            if (metadata is not null && (flag[0] & 32) != 0)
                metadata(await ReadMetadataAsync(stream, metadataLength, metadataBuffer, stop).ConfigureAwait(false));
        }
    }

    private static async ValueTask<WirelessControllerMetadata> ReadMetadataAsync(Stream stream, byte[] prefix, byte[] buffer,
        CancellationToken stop)
    {
        await stream.ReadExactlyAsync(prefix, stop).ConfigureAwait(false);
        int length = BinaryPrimitives.ReadUInt16BigEndian(prefix);
        if (length is < 1 or > WirelessControllerMetadata.MaxBytes)
            throw new IOException("Invalid Android controller metadata length.");
        await stream.ReadExactlyAsync(buffer.AsMemory(0, length), stop).ConfigureAwait(false);
        return WirelessControllerMetadata.Parse(buffer.AsSpan(0, length));
    }

    private static async ValueTask<WirelessAssociationRequest> ReadAssociationRequestAsync(Stream stream, int length, CancellationToken stop)
    {
        if (length != WirelessHostAssociation.RequestBytes)
            throw new IOException("Invalid wireless association request length.");
        byte[] request = new byte[length];
        await stream.ReadExactlyAsync(request, stop).ConfigureAwait(false);
        try { return WirelessHostAssociation.ParseRequest(request); }
        catch (InvalidDataException error) { throw new IOException(error.Message, error); }
    }

    private static async ValueTask<WirelessGameControlRequest> ReadGameControlRequestAsync(Stream stream, int length, CancellationToken stop)
    {
        if (length is < 24 or > WirelessGameControl.MaxBytes) throw new IOException("Invalid game control length.");
        byte[] payload = new byte[length];
        await stream.ReadExactlyAsync(payload, stop).ConfigureAwait(false);
        try { return WirelessGameControl.Parse(payload); }
        catch (InvalidDataException error) { throw new IOException(error.Message, error); }
    }

    private static async ValueTask<long> ReadTelemetryAsync(Stream stream, byte flags, byte[] extension,
        WirelessLatency latency, CancellationToken stop, bool metadata = false, bool association = false,
        bool events = false, bool gameControl = false)
    {
        int allowed = events ? 255 : association || gameControl ? 127 : metadata ? 63 : 31;
        if ((flags & ~allowed) != 0) throw new IOException("Invalid Mobile latency flags.");
        Volatile.Write(ref latency.Remote, flags & 3);
        Volatile.Write(ref latency.Profile, (flags >> 3) & 3);
        if ((flags & WirelessLatency.Data) == 0) return 0;
        await stream.ReadExactlyAsync(extension, stop).ConfigureAwait(false);
        return WirelessLatency.Now;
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
