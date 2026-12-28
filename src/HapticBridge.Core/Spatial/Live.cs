using System.Text;
using System.Threading.Channels;

namespace HapticBridge.Core.Spatial;

public sealed class LiveDig
{
    private readonly Channel<Emitter> queue = Channel.CreateBounded<Emitter>(
        new BoundedChannelOptions(16) { FullMode = BoundedChannelFullMode.DropOldest, SingleWriter = true });
    private readonly Emitter[] batch = new Emitter[16];

    public ReadOnlySpan<Emitter> Drain()
    {
        int count = 0;
        while (count < batch.Length && queue.Reader.TryRead(out var item)) batch[count++] = item;
        return batch.AsSpan(0, count);
    }

    public static bool TryParseLine(string text, long sequence, long observedAt, out Emitter emitter)
    {
        emitter = default;
        if (!text.Contains("ACTION[Server]", StringComparison.OrdinalIgnoreCase)) return false;
        return DigAdapter.TryParseLive(text, sequence, observedAt, out emitter);
    }

    // The server may create its log after the client starts. Tail only new lines,
    // bound both individual lines and unread file backlog, and tolerate rotation.
    public async Task Follow(string path, CancellationToken stop)
    {
        string fullPath = Path.GetFullPath(path);
        while (!File.Exists(fullPath)) await Task.Delay(50, stop);
        using var file = new FileStream(fullPath, FileMode.Open, FileAccess.Read,
            FileShare.ReadWrite | FileShare.Delete);
        file.Seek(0, SeekOrigin.End);
        var bytes = new byte[4096];
        var line = new StringBuilder(512);
        bool overflow = false;
        long sequence = 0;
        while (true)
        {
            await Task.Delay(10, stop);
            if (file.Length < file.Position)
            {
                file.Position = 0;
                line.Clear();
                overflow = false;
            }
            if (file.Length - file.Position > 65536)
            {
                file.Position = file.Length;
                line.Clear();
                overflow = false;
            }
            int count = await file.ReadAsync(bytes.AsMemory(), stop);
            for (int i = 0; i < count; i++)
            {
                if (bytes[i] != (byte)'\n')
                {
                    if (line.Length < 512) line.Append((char)bytes[i]);
                    else overflow = true;
                    continue;
                }
                string text = overflow ? string.Empty : line.ToString().TrimEnd('\r');
                line.Clear();
                overflow = false;
                if (TryParseLine(text, sequence + 1, Environment.TickCount64, out var emitter))
                {
                    sequence++;
                    queue.Writer.TryWrite(emitter);
                }
            }
        }
    }
}

public sealed class NativePriority
{
    private long until = long.MinValue;
    public bool Active(long now) => now < until;
    public bool Observe(ReadOnlySpan<short> samples, long now)
    {
        foreach (short sample in samples)
            if (sample > 8 || sample < -8) { until = now + 300; break; }
        return Active(now);
    }
}
