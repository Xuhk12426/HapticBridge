using System.Threading.Channels;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace HapticBridge.Core.Spatial;

// An identified runtime source is distinct even on the same game build.
// Legacy developer-exporter and mixed-stereo records intentionally remain unbound.
public sealed record Sample(string Key, Feature[] Bands, short[] Pcm, Emitter? Event = null, Guid CaptureId = default,
    string? RuntimeAdapterFingerprint=null);
// Fixed-size derived evidence. Each bucket summarizes 100 ms of four-band
// features; this record contains no PCM, timestamps, process text or pose data.
public sealed record TemporalBand(int Band, double EnergyMean, double EnergyPeak, double FluxMean, double FluxPeak,
    double PanMean, double DirectMean,double CorrelationMean=0);
public sealed record TemporalBin(int OffsetMs, TemporalBand[] Bands);
public sealed record FineTemporalBand(int Band,double EnergyMean,double EnergyPeak,double FluxMean,double FluxPeak);
public sealed record TemporalSummary(Guid CaptureId,int DurationMs,TemporalBin[] Bins,FineTemporalBand[]? Fine=null,
    int Version=1,string Route="mixed-stereo",string SeparationStatus="not-active");
public sealed class Observations : IAsyncDisposable
{
    private readonly Channel<Sample> pending = Channel.CreateBounded<Sample>(8);
    private static readonly short[] EmptyEnginePcm=new short[480];
    private readonly Channel<EffectHistoryCollector.Slot> historyPending=Channel.CreateBounded<EffectHistoryCollector.Slot>(32);
    private readonly EffectHistoryCollector effectCollector=new();
    private readonly Game game;
    private readonly ObservationSourceVersions? declaration;
    private readonly EventAdapter? runtimeAdapter;
    private readonly Task historyWriter;
    private readonly Func<EffectHistoryCollector.Slot,bool> enqueueHistory;
    private readonly int historyRetention;
    private readonly bool captureEngine,captureMixed;
    private int historyBusy,prunedHistories;
    // Accessed only by the asynchronous history writer while the cache lease
    // is held. Cache file metadata to avoid re-parsing every retained record
    // on each high-rate source completion.
    private sealed record RetainedHistory(long Length,long Stamp,string Id,string Provenance,bool Complete,bool Measured,
        double Peak,Guid SessionId,long Instance,long Generation,string ContextFamily,
        bool Conflict,string? Binding,EventDiscoveryMetadata? Discovery);
    private readonly Dictionary<string,RetainedHistory> historyIndex=new(StringComparer.Ordinal);
    // Positively parsed legacy foreign fingerprints are memoized at a bounded
    // size so they need not be decoded on every asynchronous completion.
    private readonly Dictionary<string,(long Length,long Stamp)> foreignHistoryIndex=new(StringComparer.Ordinal);
    private readonly Channel<TemporalSummary> temporalPending = Channel.CreateBounded<TemporalSummary>(2);
    private readonly string root, prefix;
    private readonly long limit;
    private readonly Task writer;
    private readonly Task temporalWriter;
    private long next;
    private readonly (string? Id,string? Provenance,int Band,int Pan,int Level,long At)[] eventSeen=new (string?,string?,int,int,int,long)[64];
    private long eventWindow=long.MinValue;
    private int eventCount,eventBusy;
    private int dropped, quotaDropped, disposed;
    private readonly double[,] energy = new double[50,4], flux = new double[50,4], pan = new double[50,4], direct = new double[50,4];
    private readonly double[,] correlation=new double[50,4];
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
    public int Dropped => Volatile.Read(ref dropped)+effectCollector.Dropped;
    // Shared cache byte cap/free-space refusal. Never evict another adapter
    // merely to make room for a new observation.
    public int QuotaDropped=>Volatile.Read(ref quotaDropped);
    private void DropForQuota(){Interlocked.Increment(ref quotaDropped);Interlocked.Increment(ref dropped);}
    public int PrunedHistories=>Volatile.Read(ref prunedHistories);
    public Observations(string directory, Game game, long bytes = 250_000_000,int effectHistoryRetention=64,ObservationRoute captureRoute=ObservationRoute.All,RuntimeSourceIdentity? runtime=null)
        :this(directory,game,bytes,effectHistoryRetention,captureRoute,runtime,null){}
    // Exact internal research token allows only the Engine observation cache.
    // Public runtime validation and all production paths remain unchanged.
    internal Observations(string directory,Game game,RuntimeSourceIdentity runtime,OpenAL123ResearchScope research)
        :this(directory,game,250_000_000,64,ObservationRoute.Engine,runtime,research){}
    private Observations(string directory,Game game,long bytes,int effectHistoryRetention,ObservationRoute captureRoute,RuntimeSourceIdentity? runtime,OpenAL123ResearchScope? research)
    {
        if(!Enum.IsDefined(captureRoute))throw new ArgumentOutOfRangeException(nameof(captureRoute));
        captureEngine=captureRoute!=ObservationRoute.MixedStereo;captureMixed=captureRoute!=ObservationRoute.Engine;
        this.game=game;runtimeAdapter=runtime?.Adapter;
        if(research!=null)
        {
            if(runtime==null||captureRoute!=ObservationRoute.Engine)throw new InvalidDataException("Legacy research scope is Engine observation only");
            research.RequireCurrent(game,runtime);research.RequireCachePath(directory);
        }
        else if(runtime!=null&&!runtime.Matches(game))throw new InvalidDataException("Runtime observation identity does not match game build.");
        var authored=runtime==null?AuthorizedGameDescriptor.Read(game):null;
        declaration=runtime!=null?new(runtime.EngineVersion,runtime.RuntimeVersion,runtime.AdapterFingerprint):authored!=null?new(authored.EngineVersion,authored.MiddlewareVersion,null):null;
        enqueueHistory=EnqueueHistory; historyRetention=Math.Clamp(effectHistoryRetention,1,128);
        root = Path.GetFullPath(directory);
        limit = Math.Clamp(bytes, 0, 1_000_000_000);
        prefix = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(game.Id + "|" + game.Build))) + "-";
        Files.EnsureDirectory(root);
        using (Enter(root))
            CleanupInterrupted(root,prefix);
        writer = Task.Run(Write);
        temporalWriter = Task.Run(WriteTemporal);
        historyWriter=Task.Run(WriteHistory);
    }
    // Only touch managed names for this game/build during ordinary startup;
    // explicit global clearing may remove stale parts from other games.
    private static readonly Regex SnapshotName = new(@"\A[A-F0-9]{64}-[0-9A-F-]{1,48}\.hbobs\z",RegexOptions.CultureInvariant);
    private static readonly Regex TemporalName = new(@"\A[A-F0-9]{64}-[a-f0-9]{32}\.hbtem\z",RegexOptions.CultureInvariant);
    private static readonly Regex HistoryName = new(@"\A[A-F0-9]{64}-(?:F[A-F0-9]{16}-)?[a-f0-9]{32}\.hbeffect\z",RegexOptions.CultureInvariant);
    private static readonly Regex PartName = new(@"\A[A-F0-9]{64}-[0-9A-Fa-f-]{1,64}\.(?:hbobs|hbtem|hbeffect)(?:\.[a-f0-9]{32})?\.hbpart\z",RegexOptions.CultureInvariant);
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
        ((Enum.IsDefined(e.Category)&&(e.Category is Sound.Impact or Sound.Engine or Sound.Bright or Sound.Dig || e.Discovery is { } metadata&&metadata.Check())) && ProgramGraph.ValidId(e.Id) &&
            e.Provenance is "AuthorizedFeed.Generic" or "AuthorizedFeed.FmodStudio" or "AuthorizedFeed.Wwise" or "AuthorizedFeed.OpenAL" or "AuthorizedFeed.FmodEx");
    private static bool ValidKey(string? key) => key != null && System.Text.RegularExpressions.Regex.IsMatch(key, @"\A[0-9A-F-]{1,48}\z");
    private static int LevelBucket(double level)=>level<.008?0:level<.03?1:level<.1?2:level<.3?3:4;
    private static int PanBin(double? pan)=>pan.HasValue?(int)((pan.Value+1)*4):9;
    // Engine snapshots must describe only the measured isolated source.
    // Use the production fine-to-coarse groups (Router.Offsets) and convert
    // relative spectral power to an amplitude proxy at the observed level.
    // There is no temporal or interchannel evidence in one event spectrum:
    // flux/correlation remain neutral; absent spectrum leaves all features neutral.
    private static Feature[] EngineBands(Emitter observed)
    {
        var features=new Feature[4];
        Array.Fill(features,new Feature(0,0,0,0,0,Sound.Unknown));
        if(observed.Spectrum is not { } spectrum||!EventSpectrum.Valid(spectrum))return features;
        ReadOnlySpan<int> offsets=[0,3,6,9,14];
        for(int band=0;band<features.Length;band++)
        {
            double power=0;
            for(int k=offsets[band];k<offsets[band+1];k++)power+=spectrum[k];
            if(power<=0)continue;
            features[band]=new Feature(
                Math.Clamp(observed.Level*Math.Sqrt(power),0,1),
                observed.Pan??0,observed.Pan.HasValue?observed.Confidence:0,0,0,observed.Category);
        }
        return features;
    }
    // The suffix makes bounded filename enumeration adapter-specific; the full
    // fingerprint in the record remains the authority. A short-prefix hash
    // collision must never overwrite or expose another valid runtime record.
    private static bool ValidFingerprint(string? hash)=>hash is {Length:64}&&hash.All(char.IsAsciiHexDigitUpper);
    private static string RuntimeKeySuffix(string hash)=>"-F"+hash[..16];
    private static bool ScopedKey(string key)
    {
        int separator=key.LastIndexOf('-');
        return separator>=0&&key.Length-separator==18&&key[separator+1]=='F';
    }
    private bool SnapshotScope(Sample sample)=>sample.Event==null
        ?sample.RuntimeAdapterFingerprint==null:sample.RuntimeAdapterFingerprint==declaration?.RuntimeAdapterFingerprint;
    private bool SnapshotKeyScope(string key)
    {
        if(!key.Contains('-'))return true; // mixed-stereo is always universal
        return declaration?.RuntimeAdapterFingerprint is {} hash
            ?key.EndsWith(RuntimeKeySuffix(hash),StringComparison.Ordinal)
            :!ScopedKey(key);
    }
    private static string Key(ReadOnlySpan<Feature> bands, Emitter? observed,bool legacy=false,bool sourceEnergy=false,string? runtimeFingerprint=null)
    {
        int best = Signature.Strongest(bands);
        if(sourceEnergy&&observed!=null)
            for(int j=0;j<bands.Length;j++)if(bands[j].Energy>bands[best].Energy)best=j;
        var key = Signature.Code(best, bands[best]).ToString(System.Globalization.CultureInfo.InvariantCulture);
        if (observed is { } effect)
            key += "-" + (int)effect.Category + "-" + PanBin(effect.Pan) + "-" +
                Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(effect.Provenance + "|" + effect.Id)))[..16];
        if (observed?.Spectrum is { } spectrum && EventSpectrum.Valid(spectrum))
            key += "-" + Array.IndexOf(spectrum,spectrum.Max());
        if(observed is { } e&&!legacy)key+="-"+LevelBucket(e.Level);
        if(runtimeFingerprint!=null)key+=RuntimeKeySuffix(runtimeFingerprint);
        return key;
    }
    private static bool ValidSample(Sample sample) => ValidKey(sample.Key) &&
        (sample.RuntimeAdapterFingerprint==null||sample.Event!=null&&ValidFingerprint(sample.RuntimeAdapterFingerprint)) &&
        sample.Pcm is { Length:480 } && sample.Bands is { Length:4 } &&
        sample.Bands.All(f => f.Energy is >= 0 and <= 1 && f.Pan is >= -1 and <= 1 &&
            f.Direct is >= 0 and <= 1 && f.Correlation is >= -1 and <= 1 && f.Flux is >= 0 and <= 1 &&
            Enum.IsDefined(f.Class)) &&
        (sample.Event == null || (sample.Event is { Version:1, Phase:Phase.Start, Instance:1, Milliseconds:0,
            Level:>0 and <=1, Confidence:>=0 and <=1, Position:null,Listener:null,Units:null,
            ListenerYawRadians:null,ListenerPitchRadians:null } e && SupportedEvent(e) && (e.Discovery==null||e.Discovery.Check()) && (e.Pan is >=-1 and <=1||e.Pan==null&&e.Confidence<=.25)
            && (e.Spectrum==null || EventSpectrum.Valid(e.Spectrum)))) &&
        // Old retained engine snapshots used a mixed-input flux key. Accept
        // their original on-disk identity for exact receipts/deletion; only
        // the read projection below sanitizes the actual model evidence.
        (sample.Key == Key(sample.Bands,sample.Event,sourceEnergy:true,runtimeFingerprint:sample.RuntimeAdapterFingerprint)||
            sample.RuntimeAdapterFingerprint==null&&(sample.Key==Key(sample.Bands,sample.Event)||sample.Key==Key(sample.Bands,sample.Event,legacy:true)));

    // One raw mixed snapshot per second at most. Separate bounded, derived
    // event evidence can retain distinct simultaneous cues or later spectra
    // without extending raw-audio retention. Explicit consent still required.
    public void Offer(ReadOnlySpan<Feature> bands, ReadOnlySpan<short> input, long now, ReadOnlySpan<Emitter> events = default, ReadOnlySpan<Feature> fine = default,bool primaryOnly=false)
    {
        if(!captureEngine)events=default;
        if(captureMixed&&input.Length==480&&!primaryOnly)OfferTemporal(bands, fine, now);
        else if(primaryOnly&&temporalStart>=0&&Interlocked.Exchange(ref temporalBusy,1)==0)
        {try{ResetTemporal(-1);}finally{Volatile.Write(ref temporalBusy,0);}}
        if(captureEngine&&Volatile.Read(ref disposed)==0&&limit>0)
        {
            if(Interlocked.Exchange(ref historyBusy,1)==0)
            {
                try{if(Volatile.Read(ref disposed)==0)effectCollector.Offer(events,now,enqueueHistory,game,declaration);}
                finally{Volatile.Write(ref historyBusy,0);}
            }
            else if(!events.IsEmpty)Interlocked.Increment(ref dropped);
        }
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
                    // The compact per-frame schema intentionally discards
                    // instance and host lease authority. Never turn scoped
                    // typed measurements into unauthenticated legacy replay
                    // samples; the full v5 lifecycle retains exact context.
                    if(e.Attribution!=null)continue;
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
                    var observed=new Emitter(e.Id,1,Phase.Start,0,e.Category,e.Pan,e.Pan==null?Math.Min(.25,e.Confidence):e.Confidence,e.Level,e.Provenance,Spectrum:spectrum?.ToArray(),Discovery:e.Discovery);
                    // No new raw PCM for these source-specific metadata records.
                    // The independent event renderer replays the actually measured
                    // level/direction/spectrum, not a mixed capture attributed to one cue.
                    if(pending.Writer.TryWrite(new("",EngineBands(observed),EmptyEnginePcm,observed,RuntimeAdapterFingerprint:declaration?.RuntimeAdapterFingerprint)))
                    {eventSeen[slot]=(e.Id,e.Provenance,band,panBin,levelBin,now);eventCount++;capturedEvent=true;}
                    else Interlocked.Increment(ref dropped);
                }
            }
            finally{Volatile.Write(ref eventBusy,0);}
        }
        if(capturedEvent||primaryOnly||!captureMixed)return;
        long available=Volatile.Read(ref next);
        if(now<available || bands[Signature.Strongest(bands)].Flux<.012) return;
        if(Interlocked.CompareExchange(ref next,now+1000,available)!=available || Volatile.Read(ref disposed)!=0) return;
        if(!pending.Writer.TryWrite(new("",bands.ToArray(),input.ToArray())))Interlocked.Increment(ref dropped);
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
                if(!double.IsFinite(f.Energy)||!double.IsFinite(f.Flux)||!double.IsFinite(f.Pan)||!double.IsFinite(f.Direct)||!double.IsFinite(f.Correlation)||counts[bucket,band]>=100)continue;
                var e=Math.Clamp(f.Energy,0,1);var rise=Math.Clamp(f.Flux,0,1);
                meaningful|=e>.001||rise>.001;
                energy[bucket,band]+=e; flux[bucket,band]+=rise;
                pan[bucket,band]+=Math.Clamp(f.Pan,-1,1); direct[bucket,band]+=Math.Clamp(f.Direct,0,1); correlation[bucket,band]+=Math.Clamp(f.Correlation,-1,1);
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
        Array.Clear(peakEnergy);Array.Clear(peakFlux);Array.Clear(counts);Array.Clear(correlation);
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
                    n==0?0:Round(direct[bucket,band]/n),n==0?0:Round(correlation[bucket,band]/n));
            }
            if(any)bins.Add(new(bucket*100,bands));
        }
        FineTemporalBand[]? fine=fineCount==0?null:Enumerable.Range(0,14).Select(k=>new FineTemporalBand(k,
            Round(fineEnergy[k]/fineCount),Round(finePeak[k]),Round(fineFlux[k]/fineCount),Round(fineFluxPeak[k]))).ToArray();
        return new(Guid.NewGuid(),5000,[..bins],fine,2,"mixed-stereo","not-active");
    }
    private static bool Managed(FileInfo file) => file.LinkTarget==null &&
        !file.Attributes.HasFlag(FileAttributes.ReparsePoint) &&
        (SnapshotName.IsMatch(file.Name)||TemporalName.IsMatch(file.Name)||HistoryName.IsMatch(file.Name));
    private static bool ManagedTemporal(FileInfo file)=>Managed(file)&&TemporalName.IsMatch(file.Name);
    // Both writers share the same byte quota and free-space gate under the
    // same cross-process cache lease; unrelated files are never counted/pruned.
    private bool CanWrite(long data,long replaced=0)=>new DriveInfo(Path.GetPathRoot(root)!).AvailableFreeSpace>=64_000_000&&
        new DirectoryInfo(root).EnumerateFiles().Where(Managed).Sum(f=>f.Length)-replaced+data<=limit;
    private bool EnqueueHistory(EffectHistoryCollector.Slot slot)
    { if(historyPending.Writer.TryWrite(slot))return true;Interlocked.Increment(ref dropped);return false; }
    private bool ValidHistory(EffectHistory? h)=>h is {Version:1 or 2 or 3 or 4 or 5,DurationMs:>=0 and <=30000,Points.Length:>=1 and <=128}&&
        (h.Version==1||h.SessionId!=Guid.Empty&&h.SessionOffsetMs is >=0 and <=43200000)&&h.GameId==game.Id&&h.Build==game.Build&&h.CaptureId!=Guid.Empty&&ProgramGraph.ValidId(h.Id)&&
        h.EngineVersion==declaration?.EngineVersion&&h.MiddlewareVersion==declaration?.MiddlewareVersion&&h.RuntimeAdapterFingerprint==declaration?.RuntimeAdapterFingerprint&&
        (h.Version>=4)==(h.RuntimeAdapterFingerprint!=null)&&
        (h.Version==5?h.Category==Sound.Unknown&&runtimeAdapter is {} adapter&&h.Provenance==AuthorizedEventFeed.Provenance(adapter)&&
            h.Context is {} context&&context.Matches(game.Id,game.Build,adapter,h.RuntimeAdapterFingerprint,h.SessionId,h.Id,h.Instance,h.Discovery?.StableIdentity)&&
            (context.Relations!=null||h.MetadataConflict):h.Context==null)&&
        Enum.IsDefined(h.Category)&&(h.Category is Sound.Impact or Sound.Engine or Sound.Bright or Sound.Dig||h.Discovery is {} metadata&&metadata.Check())&&
        h.Provenance is "AuthorizedFeed.Generic" or "AuthorizedFeed.FmodStudio" or "AuthorizedFeed.Wwise" or "AuthorizedFeed.OpenAL" or "AuthorizedFeed.FmodEx"&&
        h.Points.All(p=>p!=null&&p.OffsetMs>=0&&p.OffsetMs<=h.DurationMs&&p.Level is >=0 and <=1&&
           p.Pan is null or >=-1 and <=1&&p.Confidence is >=0 and <=1&&p.Concurrent is >=1 and <=32&&
           (p.Spectrum==null||EventSpectrum.Valid(p.Spectrum))&&
           (p.RelativePosition==null&&p.Units==null||p.RelativePosition is {Length:3}&&p.Units is {Length:>0 and <=20}&&p.Units.All(c=>char.IsAsciiLetterOrDigit(c)||c is '-' or '_')&&p.RelativePosition.All(x=>float.IsFinite(x)&&Math.Abs(x)<=1e6)))&&
        h.Points.Select(p=>p.OffsetMs).SequenceEqual(h.Points.Select(p=>p.OffsetMs).Distinct().Order());
    private string LegacyHistoryName(EffectHistory history)=>prefix+history.CaptureId.ToString("N")+".hbeffect";
    private string ScopedHistoryName(EffectHistory history)=>history.RuntimeAdapterFingerprint is {} hash
        ?prefix+"F"+hash[..16]+"-"+history.CaptureId.ToString("N")+".hbeffect":LegacyHistoryName(history);
    private bool CandidateHistoryScope(string name)
    {
        // New scoped filenames avoid opening unrelated adapter records. Old
        // unsuffixed v3/v4 files remain compatible and require full record
        // identity/fingerprint checks before reading or deletion.
        if(!name.StartsWith(prefix+"F",StringComparison.Ordinal))return true;
        return declaration?.RuntimeAdapterFingerprint is {} hash&&name.StartsWith(prefix+"F"+hash[..16]+"-",StringComparison.Ordinal);
    }
    private bool HistoryNameMatches(string name,EffectHistory history)=>
        name==ScopedHistoryName(history)||name==LegacyHistoryName(history);
    private static string ContextFamily(EffectHistory history)
    {
        // Advisory contexts distribute observation budget; no ID merging,
        // category inference or blacklisting, including opaque singletons.
        var meta=history.Discovery;
        string context=history.Provenance+"|"+(meta?.Bus??"").ToUpperInvariant()+"|"+(meta?.SourceHint??"").ToUpperInvariant()+"|"+meta?.Spatial;
        return Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(context)))[..32];
    }
    private static RetainedHistory IndexHistory(EffectHistory history,long length,long stamp)=>new(length,stamp,
        history.Id,history.Provenance,history.Complete,history.Complete&&DiscoveryEvidenceGate.HasPositiveSpectrum(history),
        history.Points.Max(p=>p.Level),history.SessionId,history.Instance,history.Generation,ContextFamily(history),
        history.MetadataConflict,history.Context?.Binding(history.Discovery),history.Discovery);

    private bool PriorConflict(EffectHistory h)
    {
        static bool Changed(string? a,string? b)=>a!=null&&b!=null&&!a.Equals(b,StringComparison.OrdinalIgnoreCase);
        string? binding=h.Context?.Binding(h.Discovery);
        return historyIndex.Values.Any(old=>old.Provenance==h.Provenance&&old.Id==h.Id&&
            (old.Conflict||Changed(old.Discovery?.Name,h.Discovery?.Name)||Changed(old.Discovery?.Bus,h.Discovery?.Bus)||
             Changed(old.Discovery?.SourceHint,h.Discovery?.SourceHint)||
             old.Binding!=null&&binding!=null&&(old.Binding!=binding||old.SessionId==h.SessionId&&old.Instance==h.Instance)));
    }
    private async Task WriteHistory()
    {
        await foreach(var pendingHistory in historyPending.Reader.ReadAllAsync())
            try
            {
                // Produce capture identity and serialize on the writer, never
                // use RNG or disk I/O in the real-time callback.
                var history=pendingHistory.Materialize();
                using(Enter(root))
                {
                    if(!ValidHistory(history)){Interlocked.Increment(ref dropped);continue;}
                    var entries=RefreshHistoryIndex();
                    // Carry a contrary witness forward before any eviction,
                    // including after cache reopen and at retention one.
                    if(history.Category==Sound.Unknown&&PriorConflict(history))history=history with {MetadataConflict=true};
                    byte[] data=JsonSerializer.SerializeToUtf8Bytes(history);
                    if(data.Length>131072){Interlocked.Increment(ref dropped);continue;}
                    if(!CanWrite(data.Length)){DropForQuota();continue;}
                    string file=Path.Combine(root,ScopedHistoryName(history)),part=file+"."+Guid.NewGuid().ToString("N")+".hbpart";
                    bool own=false;
                    try{using(var stream=new FileStream(part,FileMode.CreateNew,FileAccess.Write,FileShare.None)){own=true;stream.Write(data);stream.Flush(true);}
                        File.Move(part,file,false);}
                    finally{if(own&&File.Exists(part))File.Delete(part);}
                    var info=new FileInfo(file);
                    historyIndex[info.Name]=IndexHistory(history,info.Length,info.LastWriteTimeUtc.Ticks);
                    PruneHistories([info,..entries]);
                }
            }
            catch(Exception e)when(e is IOException or UnauthorizedAccessException){Interlocked.Increment(ref dropped);}
            finally{pendingHistory.Release();}
    }
    // Unique generated clip IDs may crowd out recurrent sources.
    // Reserve at most half the existing capacity for independently repeated
    // measured instances, then distribute distinct identities across advisory
    // contexts. Spare capacity keeps quiet, strong and recent examples.
    private FileInfo[] RefreshHistoryIndex()
    {
        var entries=new DirectoryInfo(root).EnumerateFiles(prefix+"*.hbeffect").Where(f=>Managed(f)&&CandidateHistoryScope(f.Name))
            .OrderByDescending(f=>f.LastWriteTimeUtc).ThenBy(f=>f.Name,StringComparer.Ordinal).ToArray();
        var existing=entries.Select(e=>e.Name).ToHashSet(StringComparer.Ordinal);
        foreach(var missing in historyIndex.Keys.Where(k=>!existing.Contains(k)).ToArray())historyIndex.Remove(missing);
        foreach(var missing in foreignHistoryIndex.Keys.Where(k=>!existing.Contains(k)).ToArray())foreignHistoryIndex.Remove(missing);
        foreach(var entry in entries)
        {
            long stamp=entry.LastWriteTimeUtc.Ticks,length=entry.Length;
            if(historyIndex.TryGetValue(entry.Name,out var cached)&&cached.Length==length&&cached.Stamp==stamp)continue;
            if(foreignHistoryIndex.TryGetValue(entry.Name,out var foreign)&&foreign==(length,stamp))continue;
            historyIndex.Remove(entry.Name);foreignHistoryIndex.Remove(entry.Name);
            try
            {
                if(length>131072)continue;
                using var stream=Files.OpenScopedRead(root,entry.FullName);
                if(stream.Length!=length)continue;
                var bytes=new byte[(int)length];stream.ReadExactly(bytes);
                if(stream.ReadByte()!=-1)continue;
                var h=JsonSerializer.Deserialize<EffectHistory>(bytes,SnapshotOptions);
                if(ValidHistory(h)&&HistoryNameMatches(entry.Name,h!))
                    historyIndex[entry.Name]=IndexHistory(h!,length,stamp);
                else if(h!=null&&h.GameId==game.Id&&h.Build==game.Build&&
                    h.RuntimeAdapterFingerprint!=declaration?.RuntimeAdapterFingerprint&&foreignHistoryIndex.Count<4096)
                    foreignHistoryIndex[entry.Name]=(length,stamp);
            }
            catch(Exception e)when(e is IOException or JsonException or UnauthorizedAccessException or InvalidDataException){}
        }
        return entries;
    }
    private void PruneHistories(FileInfo[] entries)
    {
        // Only valid current-scope records can be pruned. All other managed
        // files continue counting against the shared disk quota.
        var own=entries.Where(e=>historyIndex.ContainsKey(e.Name)).ToArray();
        if(own.Length<=historyRetention)return;
        var groups=own.GroupBy(e=>(historyIndex[e.Name].Provenance,historyIndex[e.Name].Id)).ToArray();
        var keep=new HashSet<string>(StringComparer.Ordinal);
        void Retain(IEnumerable<FileInfo> candidates,int limit){foreach(var entry in candidates){if(keep.Count>=limit)break;keep.Add(entry.Name);}}
        RetainedHistory Info(FileInfo file)=>historyIndex[file.Name];
        FileInfo Recent(IEnumerable<FileInfo> group)=>group.OrderByDescending(e=>Info(e).Conflict)
            .ThenByDescending(e=>Info(e).Measured).ThenByDescending(e=>Info(e).Complete).ThenByDescending(e=>e.LastWriteTimeUtc).First();
        (Guid SessionId,long Instance,long Generation) InstanceKey(FileInfo file)=>(Info(file).SessionId,Info(file).Instance,Info(file).Generation);
        var recurring=groups.Select(g=>g.Where(e=>Info(e).Measured).GroupBy(InstanceKey).Select(Recent).ToArray())
            .Where(g=>g.Length>=2).OrderByDescending(g=>g.Length).ThenByDescending(g=>Recent(g).LastWriteTimeUtc).ToArray();
        int recurrentReserve=historyRetention/2;
        Retain(recurring.Select(Recent),recurrentReserve);
        Retain(recurring.Select(g=>g.Where(e=>InstanceKey(e)!=InstanceKey(Recent(g)))
            .OrderBy(e=>Info(e).Peak>0?Info(e).Peak:double.MaxValue).ThenByDescending(e=>e.LastWriteTimeUtc).First()),recurrentReserve);
        Retain(recurring.Select(g=>g.OrderByDescending(e=>Info(e).Peak).ThenByDescending(e=>e.LastWriteTimeUtc).First()),recurrentReserve);
        // Round robin context strata, including any opaque singleton bucket.
        var strata=groups.Select(Recent).Where(e=>!keep.Contains(e.Name)).GroupBy(e=>Info(e).ContextFamily)
            .Select(g=>new Queue<FileInfo>(g.OrderByDescending(e=>e.LastWriteTimeUtc))).OrderByDescending(q=>q.Peek().LastWriteTimeUtc).ToArray();
        while(keep.Count<historyRetention&&strata.Any(q=>q.Count>0))
            foreach(var q in strata){if(q.Count>0)Retain([q.Dequeue()],historyRetention);if(keep.Count>=historyRetention)break;}
        Retain(groups.Select(g=>g.OrderByDescending(e=>Info(e).Complete).ThenBy(e=>Info(e).Peak>0?Info(e).Peak:double.MaxValue).ThenByDescending(e=>e.LastWriteTimeUtc).First()),historyRetention);
        Retain(groups.Select(g=>g.OrderByDescending(e=>Info(e).Complete).ThenByDescending(e=>Info(e).Peak).ThenByDescending(e=>e.LastWriteTimeUtc).First()),historyRetention);
        Retain(own.OrderByDescending(e=>Info(e).Complete).ThenByDescending(e=>e.LastWriteTimeUtc),historyRetention);
        // If any record survives for a conflicted identity, a negative
        // witness must survive too, even under the recurring-source reserve.
        foreach(var group in groups)
        {
            var witness=group.FirstOrDefault(e=>Info(e).Conflict);
            if(witness==null||keep.Contains(witness.Name))continue;
            var replace=group.FirstOrDefault(e=>keep.Contains(e.Name));
            if(replace!=null){keep.Remove(replace.Name);keep.Add(witness.Name);}
        }
        foreach(var e in own.Where(e=>!keep.Contains(e.Name)))
        {
            try
            {
                using(var stream=Files.OpenScopedRead(root,e.FullName))
                {
                    if(stream.Length>131072)continue;
                    byte[] bytes=new byte[(int)stream.Length];stream.ReadExactly(bytes);
                    if(stream.ReadByte()!=-1)continue;
                    var record=JsonSerializer.Deserialize<EffectHistory>(bytes,SnapshotOptions);
                    if(!ValidHistory(record)||!HistoryNameMatches(e.Name,record!))continue;
                }
                e.Delete();Interlocked.Increment(ref prunedHistories);
            }
            catch(Exception error)when(error is IOException or JsonException or UnauthorizedAccessException or InvalidDataException){}
            finally{historyIndex.Remove(e.Name);}
        }
    }
    public EffectHistory[] ReadHistories(int maximum=12)
    {
        var result=new List<EffectHistory>();
        using(Enter(root))
            foreach(var entry in new DirectoryInfo(root).EnumerateFiles(prefix+"*.hbeffect").Where(f=>Managed(f)&&CandidateHistoryScope(f.Name))
                .OrderByDescending(f=>f.LastWriteTimeUtc).ThenBy(f=>f.Name,StringComparer.Ordinal))
                try
                {
                    if(entry.Length>131072)continue;
                    using var stream=Files.OpenScopedRead(root,entry.FullName);
                    if(stream.Length>131072)continue;
                    byte[] bytes=new byte[(int)stream.Length];stream.ReadExactly(bytes);
                    if(stream.ReadByte()!=-1)continue;
                    var h=JsonSerializer.Deserialize<EffectHistory>(bytes,SnapshotOptions);
                    if(ValidHistory(h)&&HistoryNameMatches(entry.Name,h!))
                    {
                        result.Add(h!);
                        // Cap validated current records, not possibly foreign
                        // names in a legacy observation cache.
                        if(result.Count>=128)break;
                    }
                }
                catch(Exception e)when(e is JsonException or IOException or UnauthorizedAccessException or InvalidDataException){}
        // Diverse event IDs first, then representative quiet instances.
        var groups=result.GroupBy(h=>(h.Provenance,h.Id)).ToArray();
        return groups.Select(g=>g.OrderByDescending(h=>h.Complete).ThenByDescending(h=>h.Points.Max(p=>p.Level)).First())
            .Concat(groups.Select(g=>g.OrderByDescending(h=>h.Complete).ThenBy(h=>h.Points.Max(p=>p.Level)).First()))
            .Concat(result).DistinctBy(h=>h.CaptureId).Take(Math.Clamp(maximum,1,128)).ToArray();
    }
    private async Task WriteTemporal()
    {
        await foreach(var summary in temporalPending.Reader.ReadAllAsync())
            try
            {
                using(Enter(root))
                {
                    if(!ValidTemporal(summary)){Interlocked.Increment(ref dropped);continue;}
                    var data=JsonSerializer.SerializeToUtf8Bytes(summary);
                    if(data.Length>32768){Interlocked.Increment(ref dropped);continue;}
                    if(!CanWrite(data.Length)){DropForQuota();continue;}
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
        summary.Version is 1 or 2&&summary.Route=="mixed-stereo"&&summary.SeparationStatus=="not-active"&&summary.CaptureId!=Guid.Empty&&summary.Bins.All(b=>b!=null&&b.OffsetMs is >=0 and <5000&&b.OffsetMs%100==0&&
            b.Bands is {Length:4}&&b.Bands.All(f=>f!=null&&f.EnergyMean is >=0 and <=1&&f.EnergyPeak>=f.EnergyMean&&f.EnergyPeak<=1&&
                f.FluxMean is >=0 and <=1&&f.FluxPeak>=f.FluxMean&&f.FluxPeak<=1&&f.PanMean is >=-1 and <=1&&f.DirectMean is >=0 and <=1&&f.CorrelationMean is >=-1 and <=1)&&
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
        await foreach (var captured in pending.Reader.ReadAllAsync())
            try
            {
                // Deduplication keys use cryptographic identity hashing and
                // random capture IDs. Keep both off the real-time callback.
                var item=captured with {Key=Key(captured.Bands,captured.Event,sourceEnergy:true,runtimeFingerprint:captured.RuntimeAdapterFingerprint),CaptureId=Guid.NewGuid()};
                string file = Path.Combine(root, prefix + item.Key + ".hbobs");
                using (Enter(root))
                {
                    if(!ValidSample(item)){Interlocked.Increment(ref dropped);continue;}
                    Files.PlainDirectory(root);
                    var existing = new FileInfo(file);
                    if (existing.LinkTarget != null || (existing.Exists && (existing.Attributes & FileAttributes.ReparsePoint) != 0))
                    { Interlocked.Increment(ref dropped); continue; }
                    long priorBytes = existing.Exists ? existing.Length : 0;
                    if (existing.Exists && ReadSample(existing, out _) is { } valid && valid.Key == item.Key)
                    {
                        if(valid.RuntimeAdapterFingerprint!=item.RuntimeAdapterFingerprint)Interlocked.Increment(ref dropped);
                        // Preserve any valid competing runtime capture, including
                        // the theoretical short-suffix collision.
                        continue;
                    }
                    byte[] data = JsonSerializer.SerializeToUtf8Bytes(item);
                    if (!CanWrite(data.Length,priorBytes))
                    { DropForQuota(); continue; }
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
    public Dictionary<string, Sample> Read(out Dictionary<string, string> receipts,ObservationRoute route=ObservationRoute.All)
    {
        receipts = new(StringComparer.Ordinal);
        var result = new Dictionary<string, Sample>();
        var loaded=new List<(string File,Sample Sample,string Receipt)>();
        using (Enter(root))
            foreach(var entry in new DirectoryInfo(root).EnumerateFiles(prefix+"*.hbobs")
                .Where(f=>SnapshotName.IsMatch(f.Name)&&f.LinkTarget==null&&
                    SnapshotKeyScope(Path.GetFileNameWithoutExtension(f.Name)[prefix.Length..])&&
                    (route==ObservationRoute.All||(route==ObservationRoute.Engine)==Path.GetFileNameWithoutExtension(f.Name)[prefix.Length..].Contains('-')))
                .OrderByDescending(f=>f.LastWriteTimeUtc).ThenBy(f=>f.Name,StringComparer.Ordinal).Take(256))
            {
                string file=entry.FullName;
                try{
                    if(ReadSample(entry,out var bytes) is { } sample&&SnapshotScope(sample)&&Path.GetFileName(file)==prefix+sample.Key+".hbobs")
                        if(route==ObservationRoute.All||route==ObservationRoute.Engine&&sample.Event!=null||
                            route==ObservationRoute.MixedStereo&&sample.Event==null)
                            loaded.Add((file,sample.Event is { } measured
                                ?sample with {Bands=EngineBands(measured),Pcm=new short[480]} : sample,
                                Convert.ToHexString(SHA256.HashData(bytes))));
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
                if (!entry.Exists || ReadSample(entry,out var bytes) is not { } sample || !SnapshotScope(sample) ||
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
            foreach (var file in new DirectoryInfo(directory).EnumerateFiles("*.hbobs").Concat(new DirectoryInfo(directory).EnumerateFiles("*.hbtem")).Concat(new DirectoryInfo(directory).EnumerateFiles("*.hbeffect")))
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
            // The renderer never waits. After disposal prevents new offers,
            // wait asynchronously for any currently bounded callback to exit.
            while(Interlocked.Exchange(ref historyBusy,1)!=0)await Task.Delay(1).ConfigureAwait(false);
            try{effectCollector.Finish(enqueueHistory,game,declaration);}
            finally{Volatile.Write(ref historyBusy,0);historyPending.Writer.TryComplete();}
        }
        await Task.WhenAll(writer,temporalWriter,historyWriter);
    }
}
