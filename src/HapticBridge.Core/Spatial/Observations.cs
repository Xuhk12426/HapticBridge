using System.Threading.Channels;
using System.Text.Json;
using System.Security.Cryptography;
using System.Text;

namespace HapticBridge.Core.Spatial;

public sealed record Sample(string Key, Feature[] Bands, short[] Pcm);
public sealed class Observations : IAsyncDisposable
{
    private readonly Channel<Sample> pending = Channel.CreateBounded<Sample>(8);
    private readonly string root, prefix;
    private readonly long limit;
    private readonly Task writer;
    private long next;
    private static readonly object Gate = new();
    private int dropped;
    public int Dropped => Volatile.Read(ref dropped);
    public Observations(string directory, Game game, long bytes = 250_000_000)
    {
        root = Path.GetFullPath(directory);
        limit = Math.Clamp(bytes, 0, 1_000_000_000);
        prefix = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(game.Id + "|" + game.Build))) + "-";
        Directory.CreateDirectory(root);
        Files.PlainDirectory(root);
        lock (Gate) foreach (var p in Directory.EnumerateFiles(root, "*.hbpart")) File.Delete(p);
        writer = Task.Run(Write);
    }
    // One short phase-preserving attack snapshot per second at most. Explicit consent required.
    public void Offer(ReadOnlySpan<Feature> bands, ReadOnlySpan<short> input, long now)
    {
        if (now < next || bands.Length != 4 || input.Length != 480) return;
        int best = Signature.Strongest(bands);
        var f = bands[best];
        if (f.Flux < .012) return;
        next = now + 1000;
        var key = Signature.Code(best, f).ToString(System.Globalization.CultureInfo.InvariantCulture);
        if (!pending.Writer.TryWrite(new(key, bands.ToArray(), input.ToArray()))) Interlocked.Increment(ref dropped);
    }
    private async Task Write()
    {
        await foreach (var item in pending.Reader.ReadAllAsync())
            try
            {
                string file = Path.Combine(root, prefix + item.Key + ".hbobs");
                lock (Gate)
                {
                    if (File.Exists(file)) continue;
                    byte[] data = JsonSerializer.SerializeToUtf8Bytes(item);
                    if (new DriveInfo(Path.GetPathRoot(root)!).AvailableFreeSpace < 64_000_000 ||
                        new DirectoryInfo(root).EnumerateFiles("*.hbobs").Sum(f => f.Length) + data.Length > limit)
                    { Interlocked.Increment(ref dropped); continue; }
                    using (var temporary = new FileStream(file + ".hbpart", FileMode.CreateNew, FileAccess.Write, FileShare.None)) temporary.Write(data);
                    File.Move(file + ".hbpart", file);
                }
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { Interlocked.Increment(ref dropped); }
    }
    public Dictionary<string, Sample> Read()
    {
        var result = new Dictionary<string, Sample>();
        lock (Gate)
            foreach (var file in Directory.EnumerateFiles(root, prefix + "*.hbobs").Take(32))
            {
                if (new FileInfo(file) is not { Length: < 16384, LinkTarget: null }) continue;
                try
                {
                    if (JsonSerializer.Deserialize<Sample>(File.ReadAllBytes(file)) is { Pcm.Length: 480, Bands.Length: 4 } sample)
                        result[file] = sample;
                }
                catch (JsonException) { }
            }
        return result;
    }
    public static (int Count, long Bytes) Usage(string directory, bool clear = false)
    {
        if (!Directory.Exists(directory)) return default;
        Files.PlainDirectory(directory);
        int count = 0; long bytes = 0;
        lock (Gate)
            foreach (var file in new DirectoryInfo(directory).EnumerateFiles("*.hbobs"))
            {
                if (file.LinkTarget != null || !System.Text.RegularExpressions.Regex.IsMatch(file.Name, @"\A[A-F0-9]{64}-[0-9-]{1,20}\.hbobs\z")) continue;
                count++; bytes += file.Length;
                if (clear) file.Delete();
            }
        return (count, bytes);
    }
    public void Clear()
    {
        lock (Gate) foreach (var file in Directory.EnumerateFiles(root, prefix + "*.hbobs")) File.Delete(file);
    }
    public async ValueTask DisposeAsync() { pending.Writer.TryComplete(); await writer; }
}
