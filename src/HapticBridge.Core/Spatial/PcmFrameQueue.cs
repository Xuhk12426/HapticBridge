using System.Buffers;
using System.Threading.Channels;

namespace HapticBridge.Core.Spatial;

// Ownership transfers only after a successful enqueue. Consumers must release
// each rented frame after its final sample; drop-oldest also returns ownership.
public sealed class PcmFrameQueue : IDisposable
{
    public const int Samples = 480;
    private readonly Channel<short[]> frames;
    public PcmFrameQueue(int capacity = 4)
    {
        frames = Channel.CreateBounded<short[]>(new BoundedChannelOptions(Math.Clamp(capacity, 1, 16))
        { SingleReader = true, FullMode = BoundedChannelFullMode.DropOldest }, Release);
    }

    public bool TryWrite(ReadOnlySpan<short> source)
    {
        if (source.Length != Samples) throw new ArgumentException("Expected one 5 ms stereo block.");
        var rented = ArrayPool<short>.Shared.Rent(Samples);
        source.CopyTo(rented);
        if (frames.Writer.TryWrite(rented)) return true;
        Release(rented); return false;
    }

    public bool TryRead(out short[]? frame) => frames.Reader.TryRead(out frame);
    public static void Release(short[] frame) => ArrayPool<short>.Shared.Return(frame, clearArray: true);

    // Call after producers/consumer have quiesced; never return a frame owned
    // by the consumer here. The consumer releases its partial current block.
    public void Dispose()
    {
        frames.Writer.TryComplete();
        while (frames.Reader.TryRead(out var frame)) Release(frame);
    }
}
