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
public sealed record FineTemporalBand(int Band,double EnergyMean,double EnergyPeak,double FluxMean,double FluxPeak);
public sealed record TemporalSummary(Guid CaptureId, int DurationMs, TemporalBin[] Bins, FineTemporalBand[]? Fine = null);
public sealed class Observations : IAsyncDisposable
{
    private readonly Channel<Sample> pending = Channel.CreateBounded<Sample>(8);
    private readonly Channel<TemporalSummary> temporalPending = Channel.CreateBounded<TemporalSummary>(2);
    private readonly string root, prefix;
    private readonly long limit;
    private readonly Task writer;
    private readonly Task temporalWriter;
    private long next;
    private readonly (string? Id,string? Provenance,int Band,int Pan,int Level,long At)[] eventSeen=new (string?,string?,int,int,int,long)[64];
    private long eventWindow=long.MinValue;
    private int eventCount,eventBusy;
    private int dropped, disposed;
    private readonly double[,] energy = new double[50,4], flux = new double[50,4], pan = new double[50,4], direct = new double[50,4];
    private readonly double[,] peakEnergy = new double[50,4], peakFlux = new double[50,4];
    private readonly int[,] counts = new int[50,4];
    private long temporalStart = -1;
    private int temporalBusy, fineCount;
    private bool meaningful;
    private readonly double[] fineEnergy=new double[14],finePeak=new double[14],fineFlux=new double[14],fineFluxPeak=new double[14];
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
        (e.Category is Sound.Impact or Sound.Engine or Sound.Bright or Sound.Dig && ProgramGraph.ValidId(e.Id) &&
            e.Provenance is "AuthorizedFeed.Generic" or "AuthorizedFeed.FmodStudio" or "AuthorizedFeed.Wwise" or "AuthorizedFeed.OpenAL");
    private static bool ValidKey(string? key) => key != null && System.Text.RegularExpressions.Regex.IsMatch(key, @"\A[0-9A-F-]{1,48}\z");
    private static int LevelBucket(double level)=>level<.008?0:level<.03?1:level<.1?2:level<.3?3:4;
    private static int PanBin(double? pan)=>pan.HasValue?(int)((pan.Value+1)*4):9;
    private static string Key(ReadOnlySpan<Feature> bands, Emitter? observed,bool legacy=false)
    {
        int best = Signature.Strongest(bands);
        var key = Signature.Code(best, bands[best]).ToString(System.Globalization.CultureInfo.InvariantCulture);
        if (observed is { } effect)
            key += "-" + (int)effect.Category + "-" + PanBin(effect.Pan) + "-" +
                Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(effect.Provenance + "|" + effect.Id)))[..16];
        if (observed?.Spectrum is { } spectrum && EventSpectrum.Valid(spectrum))
            key += "-" + Array.IndexOf(spectrum,spectrum.Max());
        if(observed is { } e&&!legacy)key+="-"+LevelBucket(e.Level);
        return key;
    }
    private static bool ValidSample(Sample sample) => ValidKey(sample.Key) &&
        sample.Pcm is { Length:480 } && sample.Bands is { Length:4 } &&
        sample.Bands.All(f => f.Energy is >= 0 and <= 1 && f.Pan is >= -1 and <= 1 &&
            f.Direct is >= 0 and <= 1 && f.Correlation is >= -1 and <= 1 && f.Flux is >= 0 and <= 1 &&
            Enum.IsDefined(f.Class)) &&
        (sample.Event == null || (sample.Event is { Version:1, Phase:Phase.Start, Instance:1, Milliseconds:0,
            Level:>0 and <=1, Confidence:>=0 and <=1, Position:null,Listener:null,Units:null,
            ListenerYawRadians:null,ListenerPitchRadians:null } e && SupportedEvent(e) && (e.Pan is >=-1 and <=1||e.Pan==null&&e.Confidence<=.25)
            && (e.Spectrum==null || EventSpectrum.Valid(e.Spectrum)))) &&
        (sample.Key == Key(sample.Bands, sample.Event)||sample.Key==Key(sample.Bands,sample.Event,legacy:true));

    // One raw mixed snapshot per second at most. Separate bounded, derived
    // event evidence can retain distinct simultaneous cues or later spectra
    // without extending raw-audio retention. Explicit consent still required.
    public void Offer(ReadOnlySpan<Feature> bands, ReadOnlySpan<short> input, long now, ReadOnlySpan<Emitter> events = default, ReadOnlySpan<Feature> fine = default)
    {
        if(input.Length==480)OfferTemporal(bands, fine, now);
        if (Volatile.Read(ref disposed)!=0 || bands.Length!=4 || input.Length!=480 || limit==0) return;
        bool capturedEvent=false;
        if(!events.IsEmpty && Interlocked.Exchange(ref eventBusy,1)==0)
        {
            try
            {
                if(eventWindow==long.MinValue||now<eventWindow||now-eventWindow>=1000){eventWindow=now;eventCount=0;}
                foreach(var e in events[..Math.Min(32,events.Length)])
                {
                    if(eventCount>=4)break;
                    if(e is not {Phase:Phase.Start or Phase.Update,Version:1,Confidence:>=0 and <=1,Level:>0 and <=1}||
                        (e.Pan!=null&&e.Pan is not (>=-1 and <=1))||e.Milliseconds>now||e.Milliseconds<now-100||!SupportedEvent(e))continue;
                    var spectrum=e.Spectrum;
                    if(spectrum!=null&&!EventSpectrum.Valid(spectrum))continue;
                    int band=-1;
                    if(spectrum!=null){band=0;for(int k=1;k<spectrum.Length;k++)if(spectrum[k]>spectrum[band])band=k;}
                    int panBin=PanBin(e.Pan),levelBin=LevelBucket(e.Level),slot=-1,oldest=0;
                    for(int i=0;i<eventSeen.Length;i++){
                        var prior=eventSeen[i];
                        if(prior.Id==e.Id&&prior.Provenance==e.Provenance&&prior.Band==band&&prior.Pan==panBin&&prior.Level==levelBin){slot=i;break;}
                        if(prior.Id==null||eventSeen[oldest].Id!=null&&prior.At<eventSeen[oldest].At)oldest=i;
                    }
                    if(slot>=0&&now>=eventSeen[slot].At&&now-eventSeen[slot].At<1000)continue;
                    if(slot<0)slot=oldest;
                    var observed=new Emitter(e.Id,1,Phase.Start,0,e.Category,e.Pan,e.Pan==null?Math.Min(.25,e.Confidence):e.Confidence,e.Level,e.Provenance,Spectrum:spectrum?.ToArray());
                    // No new raw PCM for these source-specific metadata records.
                    // The independent event renderer replays the actually measured
                    // level/direction/spectrum, not a mixed capture attributed to one cue.
                    if(pending.Writer.TryWrite(new(Key(bands,observed),bands.ToArray(),new short[480],observed,Guid.NewGuid())))
                    {eventSeen[slot]=(e.Id,e.Provenance,band,panBin,levelBin,now);eventCount++;capturedEvent=true;}
                    else Interlocked.Increment(ref dropped);
                }
            }
            finally{Volatile.Write(ref eventBusy,0);}
        }
        if(capturedEvent)return;
        long available=Volatile.Read(ref next);
        if(now<available || bands[Signature.Strongest(bands)].Flux<.012) return;
        if(Interlocked.CompareExchange(ref next,now+1000,available)!=available || Volatile.Read(ref disposed)!=0) return;
        if(!pending.Writer.TryWrite(new(Key(bands,null),bands.ToArray(),input.ToArray(),null,Guid.NewGuid())))Interlocked.Increment(ref dropped);
    }
    // Called on the capture/render path. It performs bounded scalar updates;
    // serialization and disk work are handled by a separate worker.
    private void OfferTemporal(ReadOnlySpan<Feature> bands,ReadOnlySpan<Feature> fine,long now)
    {
        if(Volatile.Read(ref disposed)!=0 || bands.Length!=4 || now<0 || limit==0)return;
        // The production renderer owns this callback; guard accidental
        // simultaneous callers without blocking either audio callback.
        if(Interlocked.Exchange(ref temporalBusy,1)!=0){Interlocked.Increment(ref dropped);return;}
        try
        {
            if(temporalStart<0)temporalStart=now;
            if(now<temporalStart){ResetTemporal(now);return;}
            long elapsed=now-temporalStart;
            if(elapsed>=5000)
            {
                if(meaningful && elapsed<6000)
                {
                    var summary=BuildTemporal();
                    if(summary.Bins.Length>=40 && !temporalPending.Writer.TryWrite(summary))Interlocked.Increment(ref dropped);
                }
                ResetTemporal(now);
                elapsed=0;
            }
            int bucket=(int)(elapsed/100);
            for(int band=0;band<4;band++)
            {
                var f=bands[band];
                if(!double.IsFinite(f.Energy)||!double.IsFinite(f.Flux)||!double.IsFinite(f.Pan)||!double.IsFinite(f.Direct)||counts[bucket,band]>=100)continue;
                var e=Math.Clamp(f.Energy,0,1);var rise=Math.Clamp(f.Flux,0,1);
                meaningful|=e>.001||rise>.001;
                energy[bucket,band]+=e; flux[bucket,band]+=rise;
                pan[bucket,band]+=Math.Clamp(f.Pan,-1,1); direct[bucket,band]+=Math.Clamp(f.Direct,0,1);
                peakEnergy[bucket,band]=Math.Max(peakEnergy[bucket,band],e);
                peakFlux[bucket,band]=Math.Max(peakFlux[bucket,band],rise);
                counts[bucket,band]++;
            }
            if(fine.Length==fineEnergy.Length&&fineCount<1200)
            {
                bool valid=true;
                foreach(var f in fine)valid&=double.IsFinite(f.Energy)&&double.IsFinite(f.Flux);
                if(valid)
                {
                    for(int k=0;k<fine.Length;k++)
                    {
                        double e=Math.Clamp(fine[k].Energy,0,1),rise=Math.Clamp(fine[k].Flux,0,1);
                        fineEnergy[k]+=e;fineFlux[k]+=rise;finePeak[k]=Math.Max(finePeak[k],e);fineFluxPeak[k]=Math.Max(fineFluxPeak[k],rise);
                        meaningful|=e>.001||rise>.001;
                    }
                    fineCount++;
                }
            }
        }
        finally{Volatile.Write(ref temporalBusy,0);}
    }
    private void ResetTemporal(long now)
    {
        temporalStart=now;meaningful=false;fineCount=0;
        Array.Clear(energy);Array.Clear(flux);Array.Clear(pan);Array.Clear(direct);
        Array.Clear(peakEnergy);Array.Clear(peakFlux);Array.Clear(counts);
        Array.Clear(fineEnergy);Array.Clear(finePeak);Array.Clear(fineFlux);Array.Clear(fineFluxPeak);
    }
    private static double Round(double x)=>Math.Round(x,4);
    private TemporalSummary BuildTemporal()
    {
        var bins=new List<TemporalBin>(50);
        for(int bucket=0;bucket<50;bucket++)
        {
            var bands=new TemporalBand[4];bool any=false;
            for(int band=0;band<4;band++)
            {
                int n=counts[bucket,band];any|=n>0;
                bands[band]=new(band,n==0?0:Round(energy[bucket,band]/n),Round(peakEnergy[bucket,band]),
                    n==0?0:Round(flux[bucket,band]/n),Round(peakFlux[bucket,band]),n==0?0:Round(pan[bucket,band]/n),
                    n==0?0:Round(direct[bucket,band]/n));
            }
            if(any)bins.Add(new(bucket*100,bands));
        }
        FineTemporalBand[]? fine=fineCount==0?null:Enumerable.Range(0,14).Select(k=>new FineTemporalBand(k,
            Round(fineEnergy[k]/fineCount),Round(finePeak[k]),Round(fineFlux[k]/fineCount),Round(fineFluxPeak[k]))).ToArray();
        return new(Guid.NewGuid(),5000,[..bins],fine);
    }
    private static bool Managed(FileInfo file) => file.LinkTarget==null &&
        !file.Attributes.HasFlag(FileAttributes.ReparsePoint) &&
        (SnapshotName.IsMatch(file.Name)||TemporalName.IsMatch(file.Name));
    private static bool ManagedTemporal(FileInfo file)=>Managed(file)&&TemporalName.IsMatch(file.Name);
    // Both writers share the same byte quota and free-space gate under the
    // same cross-process cache lease; unrelated files are never counted/pruned.
    private bool CanWrite(long data,long replaced=0)=>new DriveInfo(Path.GetPathRoot(root)!).AvailableFreeSpace>=64_000_000&&
        new DirectoryInfo(root).EnumerateFiles().Where(Managed).Sum(f=>f.Length)-replaced+data<=limit;
    private async Task WriteTemporal()
    {
        await foreach(var summary in temporalPending.Reader.ReadAllAsync())
            try
            {
                using(Enter(root))
                {
                    if(!ValidTemporal(summary)){Interlocked.Increment(ref dropped);continue;}
                    var data=JsonSerializer.SerializeToUtf8Bytes(summary);
                    if(data.Length>32768||!CanWrite(data.Length)){Interlocked.Increment(ref dropped);continue;}
                    string name=prefix+summary.CaptureId.ToString("N")+".hbtem";
                    string file=Path.Combine(root,name),part=file+"."+Guid.NewGuid().ToString("N")+".hbpart";
                    bool own=false;
                    try
                    {
                        using(var stream=new FileStream(part,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                        {own=true;stream.Write(data);stream.Flush(true);}
                        File.Move(part,file,overwrite:false);
                    }
                    finally{if(own&&File.Exists(part))File.Delete(part);}
                    foreach(var old in new DirectoryInfo(root).EnumerateFiles(prefix+"*.hbtem").Where(ManagedTemporal).OrderByDescending(f=>f.LastWriteTimeUtc).ThenBy(f=>f.Name,StringComparer.Ordinal).Skip(8))
                        old.Delete();
                    foreach(var old in new DirectoryInfo(root).EnumerateFiles("*.hbtem").Where(ManagedTemporal).OrderByDescending(f=>f.LastWriteTimeUtc).ThenBy(f=>f.Name,StringComparer.Ordinal).Skip(64))
                        old.Delete();
                }
            }
            catch(Exception e) when(e is IOException or UnauthorizedAccessException){Interlocked.Increment(ref dropped);}
    }
    private static bool ValidTemporal(TemporalSummary? summary)=>summary is {DurationMs:5000,Bins.Length:>=40 and <=50} &&
        summary.CaptureId!=Guid.Empty&&summary.Bins.All(b=>b!=null&&b.OffsetMs is >=0 and <5000&&b.OffsetMs%100==0&&
            b.Bands is {Length:4}&&b.Bands.All(f=>f!=null&&f.EnergyMean is >=0 and <=1&&f.EnergyPeak>=f.EnergyMean&&f.EnergyPeak<=1&&
                f.FluxMean is >=0 and <=1&&f.FluxPeak>=f.FluxMean&&f.FluxPeak<=1&&f.PanMean is >=-1 and <=1&&f.DirectMean is >=0 and <=1)&&
            b.Bands.Select(f=>f.Band).SequenceEqual([0,1,2,3]))&&
        summary.Bins.Select(b=>b.OffsetMs).SequenceEqual(summary.Bins.Select(b=>b.OffsetMs).Distinct().Order())&&
        (summary.Fine==null||summary.Fine is {Length:14}&&summary.Fine.All(f=>f!=null&&f.EnergyMean is >=0 and <=1&&f.EnergyPeak>=f.EnergyMean&&f.EnergyPeak<=1&&
            f.FluxMean is >=0 and <=1&&f.FluxPeak>=f.FluxMean&&f.FluxPeak<=1)&&summary.Fine.Select(f=>f.Band).SequenceEqual(Enumerable.Range(0,14)));
    public TemporalSummary[] ReadTemporal()
    {
        var result=new List<TemporalSummary>();
        using(Enter(root))
            foreach(var entry in new DirectoryInfo(root).EnumerateFiles(prefix+"*.hbtem").Where(ManagedTemporal)
                .OrderByDescending(f=>f.LastWriteTimeUtc).ThenBy(f=>f.Name,StringComparer.Ordinal).Take(8))
                try
                {
                    if(entry.Length>32768)continue;
                    using var stream=Files.OpenScopedRead(root,entry.FullName);
                    if(stream.Length>32768)continue;
                    byte[] payload=new byte[(int)stream.Length];stream.ReadExactly(payload);
                    if(stream.ReadByte()!=-1)continue;
                    var item=JsonSerializer.Deserialize<TemporalSummary>(payload,SnapshotOptions);
                    if(ValidTemporal(item)&&entry.Name==prefix+item!.CaptureId.ToString("N")+".hbtem")result.Add(item);
                }
                catch(Exception e) when(e is JsonException or IOException or UnauthorizedAccessException or InvalidDataException){}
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
                    if (!CanWrite(data.Length,priorBytes))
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
        var loaded=new List<(string File,Sample Sample,string Receipt)>();
        using (Enter(root))
            foreach(var entry in new DirectoryInfo(root).EnumerateFiles(prefix+"*.hbobs")
                .Where(f=>SnapshotName.IsMatch(f.Name)&&f.LinkTarget==null)
                .OrderByDescending(f=>f.LastWriteTimeUtc).ThenBy(f=>f.Name,StringComparer.Ordinal).Take(64))
            {
                string file=entry.FullName;
                try{
                    if(ReadSample(entry,out var bytes) is { } sample&&Path.GetFileName(file)==prefix+sample.Key+".hbobs")
                        loaded.Add((file,sample,Convert.ToHexString(SHA256.HashData(bytes))));
                }
                catch(Exception error)when(error is JsonException or IOException or UnauthorizedAccessException){}
            }
        // Prefer one representative measured spectrum per distinct game cue,
        // then fill the remaining bounded slots by recency. Exact selected
        // receipts still govern deletion. The index is the actual dictionary order.
        var groups=loaded.Where(x=>x.Sample.Event!=null)
            .GroupBy(x=>(x.Sample.Event!.Value.Provenance,x.Sample.Event!.Value.Id)).ToArray();
        var diverse=groups.Select(group=>group.OrderByDescending(x=>x.Sample.Event!.Value.Spectrum!=null)
            .ThenByDescending(x=>x.Sample.Event!.Value.Level).First());
        var quiet=groups.Select(group=>group.OrderByDescending(x=>x.Sample.Event!.Value.Spectrum!=null)
            .ThenBy(x=>x.Sample.Event!.Value.Level).First());
        // Diverse identities first, then distinct lower-level evidence before
        // redundant recent strong snapshots. Larger catalogs are processed by
        // bounded incremental jobs; receipts remain exact.
        foreach(var item in diverse.Concat(quiet).Concat(loaded).DistinctBy(x=>x.File).Take(8))
        {result[item.File]=item.Sample;receipts[Path.GetFileName(item.File)]=item.Receipt;}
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
                if (!Managed(file)) continue;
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
                if(Managed(file))File.Delete(file.FullName);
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
