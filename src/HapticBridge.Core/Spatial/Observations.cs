using System.Threading.Channels;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace HapticBridge.Core.Spatial;

public sealed record Sample(string Key, Feature[] Bands, short[] Pcm, Emitter? Event = null, Guid CaptureId = default);
// Fixed-size derived evidence. Each bucket summarizes 100 ms of four-band
// features; this record contains no PCM, timestamps, process text or pose data.
public sealed record TemporalBand(int Band, double EnergyMean, double EnergyPeak, double FluxMean, double FluxPeak,
    double PanMean, double DirectMean);
public sealed record TemporalBin(int OffsetMs, TemporalBand[] Bands);
public sealed record TemporalSummary(Guid CaptureId, int DurationMs, TemporalBin[] Bins);
public sealed class Observations : IAsyncDisposable
{
    private readonly Channel<Sample> pending = Channel.CreateBounded<Sample>(8);
    private readonly Channel<TemporalSummary> temporalPending = Channel.CreateBounded<TemporalSummary>(2);
    private readonly string root, prefix;
    private readonly long limit;
    private readonly Task writer;
    private readonly Task temporalWriter;
    private long next;
    private int dropped, disposed;
    private readonly double[,] energy = new double[50,4], flux = new double[50,4], pan = new double[50,4], direct = new double[50,4];
    private readonly double[,] peakEnergy = new double[50,4], peakFlux = new double[50,4];
    private readonly int[,] counts = new int[50,4];
    private long temporalStart = -1;
    // A named mutex scoped to the normalized cache directory serializes
    // cooperating app processes as well as threads. Never acquired on the
    // audio callback. Abandoned ownership is recovered after a crash.
    private sealed class CacheLease(Mutex mutex) : IDisposable
    {
        public void Dispose(){mutex.ReleaseMutex();mutex.Dispose();}
    }
    private static CacheLease Enter(string directory)
    {
        string root=Files.PlainDirectory(directory);
        string identity=OperatingSystem.IsWindows()?root.ToUpperInvariant():root;
        string name="HapticBridge.ObservationCache."+Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(identity)));
        var mutex=new Mutex(false,name);
        try
        {
            try {if(!mutex.WaitOne(TimeSpan.FromSeconds(2)))throw new IOException("Observation cache is busy. Retry after the current operation.");}
            catch(AbandonedMutexException) { /* this thread owns the mutex */ }
            return new CacheLease(mutex);
        }
        catch {mutex.Dispose();throw;}
    }
    public int Dropped => Volatile.Read(ref dropped);
    public Observations(string directory, Game game, long bytes = 250_000_000)
    {
        root = Path.GetFullPath(directory);
        limit = Math.Clamp(bytes, 0, 1_000_000_000);
        prefix = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(game.Id + "|" + game.Build))) + "-";
        Files.EnsureDirectory(root);
        using (Enter(root))
            CleanupInterrupted(root,prefix);
        writer = Task.Run(Write);
        temporalWriter = Task.Run(WriteTemporal);
    }
    // Only touch managed names for this game/build during ordinary startup;
    // explicit global clearing may remove stale parts from other games.
    private static readonly Regex SnapshotName = new(@"\A[A-F0-9]{64}-[0-9A-F-]{1,48}\.hbobs\z",RegexOptions.CultureInvariant);
    private static readonly Regex TemporalName = new(@"\A[A-F0-9]{64}-[a-f0-9]{32}\.hbtem\z",RegexOptions.CultureInvariant);
    private static readonly Regex PartName = new(@"\A[A-F0-9]{64}-[0-9A-Fa-f-]{1,48}\.(?:hbobs|hbtem)(?:\.[a-f0-9]{32})?\.hbpart\z",RegexOptions.CultureInvariant);
    private static void CleanupInterrupted(string directory,string? scope)
    {
        // Grace period preserves a recent partial managed write from an
        // older process that did not participate in the named mutex.
        var cutoff=DateTime.UtcNow.AddHours(-1);
        foreach(var part in new DirectoryInfo(directory).EnumerateFiles((scope??"")+"*.hbpart"))
            if(part.LinkTarget==null && !part.Attributes.HasFlag(FileAttributes.ReparsePoint) &&
                PartName.IsMatch(part.Name) && part.LastWriteTimeUtc<cutoff)
                File.Delete(part.FullName);
    }
        private static readonly JsonSerializerOptions SnapshotOptions = new()
    {
        AllowDuplicateProperties = false,
        UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow
    };
    private static bool SupportedEvent(Emitter e) =>
        e is { Id: "dig", Category: Sound.Dig, Provenance: "HB_DIG_V1" } ||
        e is { Id: "cue", Category: Sound.Impact, Provenance: "Minetest.devtest.cue-v2" } ||
        (e.Category is Sound.Impact or Sound.Engine && ProgramGraph.ValidId(e.Id) &&
            e.Provenance is "AuthorizedFeed.Generic" or "AuthorizedFeed.FmodStudio" or "AuthorizedFeed.Wwise" or "AuthorizedFeed.OpenAL");
    private static bool ValidKey(string? key) => key != null && System.Text.RegularExpressions.Regex.IsMatch(key, @"\A[0-9A-F-]{1,48}\z");
    private static string Key(ReadOnlySpan<Feature> bands, Emitter? observed)
    {
        int best = Signature.Strongest(bands);
        var key = Signature.Code(best, bands[best]).ToString(System.Globalization.CultureInfo.InvariantCulture);
        if (observed is { } effect)
            key += "-" + (int)effect.Category + "-" + (int)((effect.Pan!.Value + 1) * 4) + "-" +
                Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(effect.Provenance + "|" + effect.Id)))[..16];
        return key;
    }
    private static bool ValidSample(Sample sample) => ValidKey(sample.Key) &&
        sample.Pcm is { Length:480 } && sample.Bands is { Length:4 } &&
        sample.Bands.All(f => f.Energy is >= 0 and <= 1 && f.Pan is >= -1 and <= 1 &&
            f.Direct is >= 0 and <= 1 && f.Correlation is >= -1 and <= 1 && f.Flux is >= 0 and <= 1 &&
            Enum.IsDefined(f.Class)) &&
        (sample.Event == null || (sample.Event is { Version:1, Phase:Phase.Start, Instance:1, Milliseconds:0,
            Level:>0 and <=1, Confidence:>=0 and <=1, Pan:>=-1 and <=1, Position:null,Listener:null,Units:null,
            ListenerYawRadians:null,ListenerPitchRadians:null } e && SupportedEvent(e))) &&
        sample.Key == Key(sample.Bands, sample.Event);

    // One short phase-preserving attack snapshot per second at most. Explicit consent required.
    public void Offer(ReadOnlySpan<Feature> bands, ReadOnlySpan<short> input, long now, ReadOnlySpan<Emitter> events = default)
    {
        OfferTemporal(bands, now);
        long available=Volatile.Read(ref next);
        if (Volatile.Read(ref disposed)!=0 || now < available || bands.Length != 4 || input.Length != 480) return;
        int best = Signature.Strongest(bands);
        var f = bands[best];
        // Retain explicitly supported meaningful event types only. Never persist listener poses or log text.
        Emitter? observed = null;
        foreach (var e in events[..Math.Min(32, events.Length)])
        {
            if (e is not { Phase: Phase.Start, Version: 1, Pan: >= -1 and <= 1,
                    Confidence: >= 0 and <= 1, Level: > 0 and <= 1 } ||
                e.Milliseconds > now || e.Milliseconds < now - 100) continue;
            if (SupportedEvent(e))
            {
                observed = new Emitter(e.Id, 1, Phase.Start, 0, e.Category, e.Pan, e.Confidence, e.Level, e.Provenance);
                break;
            }
        }
        if (observed == null && f.Flux < .012) return;
        if(Interlocked.CompareExchange(ref next,now+1000,available)!=available || Volatile.Read(ref disposed)!=0) return;
        var key = Key(bands, observed);
        if (!pending.Writer.TryWrite(new(key, bands.ToArray(), input.ToArray(), observed, Guid.NewGuid()))) Interlocked.Increment(ref dropped);
    }
    // Called on the capture/render path. It performs bounded scalar updates;
    // serialization and disk work are handled by a separate worker.
    private void OfferTemporal(ReadOnlySpan<Feature> bands,long now)
    {
        if(Volatile.Read(ref disposed)!=0 || bands.Length!=4)return;
        if(temporalStart<0){temporalStart=now;}
        long elapsed=now-temporalStart;
        if(elapsed<0){ResetTemporal(now);return;}
        int bucket=(int)(elapsed/100);
        if(bucket>=50)
        {
            var summary=BuildTemporal();
            if(summary.Bins.Length>0 && !temporalPending.Writer.TryWrite(summary))Interlocked.Increment(ref dropped);
            ResetTemporal(now);
            bucket=0;
        }
        for(int band=0;band<4;band++)
        {
            var f=bands[band];
            if(!double.IsFinite(f.Energy)||!double.IsFinite(f.Flux)||!double.IsFinite(f.Pan)||!double.IsFinite(f.Direct))continue;
            energy[bucket,band]+=Math.Clamp(f.Energy,0,1); flux[bucket,band]+=Math.Clamp(f.Flux,0,1);
            pan[bucket,band]+=Math.Clamp(f.Pan,-1,1); direct[bucket,band]+=Math.Clamp(f.Direct,0,1);
            peakEnergy[bucket,band]=Math.Max(peakEnergy[bucket,band],Math.Clamp(f.Energy,0,1));
            peakFlux[bucket,band]=Math.Max(peakFlux[bucket,band],Math.Clamp(f.Flux,0,1));
            counts[bucket,band]++;
        }
    }
    private void ResetTemporal(long now)
    {
        temporalStart=now;
        Array.Clear(energy);Array.Clear(flux);Array.Clear(pan);Array.Clear(direct);
        Array.Clear(peakEnergy);Array.Clear(peakFlux);Array.Clear(counts);
    }
    private TemporalSummary BuildTemporal()
    {
        var bins=new List<TemporalBin>(50);
        for(int bucket=0;bucket<50;bucket++)
        {
            var bands=new TemporalBand[4];bool any=false;
            for(int band=0;band<4;band++)
            {
                int n=counts[bucket,band];any|=n>0;
                bands[band]=new(band,n==0?0:energy[bucket,band]/n,peakEnergy[bucket,band],
                    n==0?0:flux[bucket,band]/n,peakFlux[bucket,band],n==0?0:pan[bucket,band]/n,
                    n==0?0:direct[bucket,band]/n);
            }
            if(any)bins.Add(new(bucket*100,bands));
        }
        return new(Guid.NewGuid(),5000,[..bins]);
    }
    private async Task WriteTemporal()
    {
        await foreach(var summary in temporalPending.Reader.ReadAllAsync())
            try
            {
                using(Enter(root))
                {
                    var data=JsonSerializer.SerializeToUtf8Bytes(summary);
                    if(data.Length>32768){Interlocked.Increment(ref dropped);continue;}
                    string name=prefix+summary.CaptureId.ToString("N")+".hbtem";
                    string file=Path.Combine(root,name),part=file+"."+Guid.NewGuid().ToString("N")+".hbpart";
                    bool own=false;
                    try
                    {
                        using(var stream=new FileStream(part,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                        {own=true;stream.Write(data);stream.Flush(true);}
                        File.Move(part,file,overwrite:true);
                    }
                    finally{if(own&&File.Exists(part))File.Delete(part);}
                    foreach(var old in new DirectoryInfo(root).EnumerateFiles(prefix+"*.hbtem").OrderByDescending(f=>f.LastWriteTimeUtc).Skip(8))
                        if(old.LinkTarget==null)old.Delete();
                    foreach(var old in new DirectoryInfo(root).EnumerateFiles("*.hbtem").OrderByDescending(f=>f.LastWriteTimeUtc).Skip(64))
                        if(old.LinkTarget==null)old.Delete();
                }
            }
            catch(Exception e) when(e is IOException or UnauthorizedAccessException){Interlocked.Increment(ref dropped);}
    }
    private static bool ValidTemporal(TemporalSummary? summary)=>summary is {DurationMs:5000,Bins.Length:>0 and <=50} &&
        summary.Bins.Select(b=>b.OffsetMs).Distinct().Count()==summary.Bins.Length && summary.Bins.All(b=>
            b.OffsetMs is >=0 and <5000 && b.OffsetMs%100==0 && b.Bands is {Length:4} && b.Bands.Select(f=>f.Band).SequenceEqual([0,1,2,3]) &&
            b.Bands.All(f=>double.IsFinite(f.EnergyMean)&&f.EnergyMean is >=0 and <=1 && double.IsFinite(f.EnergyPeak)&&f.EnergyPeak is >=0 and <=1 &&
                double.IsFinite(f.FluxMean)&&f.FluxMean is >=0 and <=1 && double.IsFinite(f.FluxPeak)&&f.FluxPeak is >=0 and <=1 &&
                double.IsFinite(f.PanMean)&&f.PanMean is >=-1 and <=1 && double.IsFinite(f.DirectMean)&&f.DirectMean is >=0 and <=1));
    public TemporalSummary[] ReadTemporal()
    {
        var result=new List<TemporalSummary>();
        using(Enter(root))
            foreach(var entry in new DirectoryInfo(root).EnumerateFiles(prefix+"*.hbtem").Where(f=>f.LinkTarget==null)
                .OrderByDescending(f=>f.LastWriteTimeUtc).Take(8))
                try
                {
                    if(entry.Length>32768)continue;
                    using var stream=Files.OpenScopedRead(root,entry.FullName);
                    var item=JsonSerializer.Deserialize<TemporalSummary>(stream,SnapshotOptions);
                    if(ValidTemporal(item))result.Add(item!);
                }
                catch(Exception e) when(e is JsonException or IOException or UnauthorizedAccessException){}
        return [..result];
    }
    private async Task Write()
    {
        await foreach (var item in pending.Reader.ReadAllAsync())
            try
            {
                string file = Path.Combine(root, prefix + item.Key + ".hbobs");
                using (Enter(root))
                {
                    if(!ValidSample(item)){Interlocked.Increment(ref dropped);continue;}
                    Files.PlainDirectory(root);
                    var existing = new FileInfo(file);
                    if (existing.LinkTarget != null || (existing.Exists && (existing.Attributes & FileAttributes.ReparsePoint) != 0))
                    { Interlocked.Increment(ref dropped); continue; }
                    long priorBytes = existing.Exists ? existing.Length : 0;
                    if (existing.Exists && ReadSample(existing, out _) is { } valid && valid.Key == item.Key) continue;
                    byte[] data = JsonSerializer.SerializeToUtf8Bytes(item);
                    if (new DriveInfo(Path.GetPathRoot(root)!).AvailableFreeSpace < 64_000_000 ||
                        new DirectoryInfo(root).EnumerateFiles("*.hbobs").Where(f=>SnapshotName.IsMatch(f.Name) && f.LinkTarget==null).Sum(f => f.Length) - priorBytes + data.Length > limit)
                    { Interlocked.Increment(ref dropped); continue; }
                    string part=file+"."+Guid.NewGuid().ToString("N")+".hbpart";
                    bool own=false;
                    try
                    {
                        using(var temporary=new FileStream(part,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                        {
                            own=true;temporary.Write(data);temporary.Flush(true);
                        }
                        File.Move(part,file,overwrite:existing.Exists);
                    }
                    finally {if(own && File.Exists(part)) File.Delete(part);}
                }
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { Interlocked.Increment(ref dropped); }
    }
    private static Sample? ReadSample(FileInfo entry, out byte[] bytes)
    {
        bytes = [];
        try
        {
            if (entry.LinkTarget != null || (entry.Attributes & FileAttributes.ReparsePoint) != 0 || entry.Length >= 16384) return null;
            using var stream = Files.OpenScopedRead(entry.DirectoryName!,entry.FullName);
            int length = checked((int)stream.Length);
            if (length >= 16384) return null;
            bytes = new byte[length];
            stream.ReadExactly(bytes);
            if (stream.ReadByte() != -1) return null;
            return JsonSerializer.Deserialize<Sample>(bytes, SnapshotOptions) is { } sample && ValidSample(sample) ? sample : null;
        }
        catch (Exception e) when (e is JsonException or IOException or UnauthorizedAccessException or OverflowException or InvalidDataException) { return null; }
    }
    public Dictionary<string, Sample> Read() => Read(out _);
    public Dictionary<string, Sample> Read(out Dictionary<string, string> receipts)
    {
        receipts = new(StringComparer.Ordinal);
        var result = new Dictionary<string, Sample>();
        using (Enter(root))
            foreach (var entry in new DirectoryInfo(root).EnumerateFiles(prefix+"*.hbobs")
                .Where(f=>SnapshotName.IsMatch(f.Name) && f.LinkTarget==null)
                .OrderByDescending(f=>f.LastWriteTimeUtc).ThenBy(f=>f.Name,StringComparer.Ordinal).Take(64))
            {
                string file=entry.FullName;
                try
                {
                    if (ReadSample(entry, out var bytes) is { } sample &&
                        Path.GetFileName(file) == prefix + sample.Key + ".hbobs")
                    {
                        result[file] = sample;
                        receipts[Path.GetFileName(file)] = Convert.ToHexString(SHA256.HashData(bytes));
                        if (result.Count == 8) break;
                    }
                }
                catch (Exception error) when (error is JsonException or IOException or UnauthorizedAccessException) { }
            }
        return result;
    }
    // Only delete the exact observation read by the successful job. A newly
    // captured observation with the same quantized key has a different CaptureId.
    public void ClearProcessed(IReadOnlyDictionary<string, string> receipts)
    {
        using (Enter(root))
        {
            foreach (var (name, digest) in receipts)
            {
                if (!name.StartsWith(prefix, StringComparison.Ordinal) ||
                    !SnapshotName.IsMatch(name)) continue;
                var file = Path.Combine(root, name);
                var entry = new FileInfo(file);
                if (!entry.Exists || ReadSample(entry,out var bytes) is not { } sample ||
                    name != prefix + sample.Key + ".hbobs") continue;
                if (Convert.ToHexString(SHA256.HashData(bytes)) == digest) File.Delete(file);
            }
        }
    }
    public static (int Count, long Bytes) Usage(string directory, bool clear = false)
    {
        if (!Directory.Exists(directory)) return default;
        Files.PlainDirectory(directory);
        int count = 0; long bytes = 0;
        using (Enter(directory))
        {
            foreach (var file in new DirectoryInfo(directory).EnumerateFiles("*.hbobs").Concat(new DirectoryInfo(directory).EnumerateFiles("*.hbtem")))
            {
                if (file.LinkTarget != null || !(SnapshotName.IsMatch(file.Name) || TemporalName.IsMatch(file.Name))) continue;
                count++; bytes += file.Length;
                if (clear) file.Delete();
            }
            if(clear)CleanupInterrupted(directory,null);
        }
        return (count, bytes);
    }
    public void Clear()
    {
        using (Enter(root))
            foreach(var file in new DirectoryInfo(root).EnumerateFiles(prefix+"*"))
                if(file.LinkTarget==null && (SnapshotName.IsMatch(file.Name)||TemporalName.IsMatch(file.Name)))File.Delete(file.FullName);
    }
    public async ValueTask DisposeAsync()
    {
        if(Interlocked.Exchange(ref disposed,1)==0)
        {
            pending.Writer.TryComplete();temporalPending.Writer.TryComplete();
        }
        await Task.WhenAll(writer,temporalWriter);
    }
}
