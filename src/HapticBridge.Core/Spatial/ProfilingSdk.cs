using System.Text.Json;
using System.Security.Cryptography;

namespace HapticBridge.Core.Spatial;

public sealed record Capabilities(bool GameLoopback, bool DigLog, string Output, bool HardwareConnected, EventAdapter? DeveloperFeed = null, AuthorizedGameDescriptor? DeclaredExporter = null,RuntimeSourceIdentity? RuntimeAdapter=null)
{
    public EventAdapter? EngineFeed=>RuntimeAdapter?.Adapter??DeveloperFeed;
}
public sealed record Asset(string Format, long Bytes, string PrefixHash, Feature[]? Spectrum,
    string? Codec=null,int? Channels=null,int? SampleRate=null);
public readonly record struct AudioAssetHeader(string? Codec,int? Channels,int? SampleRate);
public sealed record Measurements(double LeftRms, double RightRms, int Peak, int Limited, double MicrosecondsPerBlock);

public static class ProfilingSdk
{
    // Bounded format evidence only. Public Ogg identification headers and
    // WAV format descriptors do not constitute decoded audio or runtime support.
    public static AudioAssetHeader InspectHeader(ReadOnlySpan<byte> b)
    {
        if(b.Length>=27&&b[..4].SequenceEqual("OggS"u8)&&b[4]==0)
        {
            int segments=b[26],start=27+segments;
            if(start>b.Length)return default;
            int packet=0;bool complete=false;
            for(int i=0;i<segments;i++){packet+=b[27+i];if(b[27+i]<255){complete=true;break;}}
            if(!complete||packet>b.Length-start)return default;
            var header=b.Slice(start,packet);
            if(header.Length>=16&&header[..8].SequenceEqual("OpusHead"u8)&&header[8] is >=1 and <=15 && header[9]>0)
                return new("Ogg Opus",header[9],48000);
            if(header.Length>=16&&header[0]==1&&header.Slice(1,6).SequenceEqual("vorbis"u8)&&
                System.Buffers.Binary.BinaryPrimitives.ReadUInt32LittleEndian(header[7..])==0&&header[11]>0)
            {
                uint rate=System.Buffers.Binary.BinaryPrimitives.ReadUInt32LittleEndian(header[12..]);
                if(rate is >=8000 and <=384000)return new("Ogg Vorbis",header[11],(int)rate);
            }
            return new("Ogg container",null,null);
        }
        if(b.Length>=12&&b[..4].SequenceEqual("RIFF"u8)&&b.Slice(8,4).SequenceEqual("WAVE"u8))
        {
            int p=12;
            while(p<=b.Length-8)
            {
                var chunk=b[p..];uint size=System.Buffers.Binary.BinaryPrimitives.ReadUInt32LittleEndian(chunk[4..]);
                if(size>(uint)(chunk.Length-8))break;
                if(chunk[..4].SequenceEqual("fmt "u8)&&size>=16)
                {
                    var fmt=chunk[8..];int format=System.Buffers.Binary.BinaryPrimitives.ReadUInt16LittleEndian(fmt);
                    int channels=System.Buffers.Binary.BinaryPrimitives.ReadUInt16LittleEndian(fmt[2..]);
                    uint rate=System.Buffers.Binary.BinaryPrimitives.ReadUInt32LittleEndian(fmt[4..]);
                    int bits=System.Buffers.Binary.BinaryPrimitives.ReadUInt16LittleEndian(fmt[14..]);
                    if(channels is <1 or >32 || rate is <8000 or >384000)return default;
                    return new(format==1?$"PCM{bits}":format==3?"IEEE float":$"WAVE codec {format}",channels,(int)rate);
                }
                p+=checked(8+(int)size+(int)(size&1));
            }
            return new("RIFF WAVE container",null,null);
        }
        if(b.Length>=4&&b[..4].SequenceEqual("BKHD"u8))return new("Wwise bank header hint",null,null);
        if(b.Length>=4&&b[..4].SequenceEqual("FSB5"u8))return new("FSB5 container hint",null,null);
        return default;
    }

    public static Asset[] Assets(Game game, CancellationToken stop)
    {
        if (game.Folder == null) return [];
        string dir = Files.PlainDirectory(game.Folder);
        var options = new EnumerationOptions
        {
            RecurseSubdirectories = true,
            MaxRecursionDepth = 3,
            AttributesToSkip = FileAttributes.ReparsePoint,
            IgnoreInaccessible = true
        };
        var assets = new List<Asset>();
        foreach (string path in Directory.EnumerateFiles(dir, "*", options).Take(3000))
        {
            stop.ThrowIfCancellationRequested();
            var ext = Path.GetExtension(path).ToLowerInvariant();
            if (ext is not (".wav" or ".bank" or ".bnk" or ".ogg" or ".wem")) continue;
            try
            {
                Files.PlainDirectory(Path.GetDirectoryName(path)!);
                if (new FileInfo(path).LinkTarget != null) continue;
                using var stream = Files.OpenScopedRead(dir,path);
                byte[] header = new byte[(int)Math.Min(4096, stream.Length)];
                stream.ReadExactly(header);
                Feature[]? spectrum = null;
                if (ext == ".wav")
                {
                    try
                    {
                        stream.Position=0;
                        var samples = DiagnosticLab.Wave(stream,maxSeconds:1);
                        var engine = new SpatialEngine(SpatialProfile.Universal);
                        var output = new short[480];
                        double peak = 0;
                        for (int i = 0; i < Math.Min(80, samples.Length / 480); i++)
                        {
                            var ev = engine.Render(samples.AsSpan(i * 480, 480), output);
                            if (ev.Bass > peak) { peak = ev.Bass; spectrum = engine.Features.ToArray(); }
                        }
                    }
                    catch (InvalidDataException) { }
                }
                var metadata=InspectHeader(header);
                assets.Add(new(ext, stream.Length, Convert.ToHexString(SHA256.HashData(header))[..16], spectrum,
                    metadata.Codec,metadata.Channels,metadata.SampleRate));
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or InvalidDataException) { }
            if (assets.Count == 12) break;
        }
        return assets.ToArray();
    }

    public static Measurements Replay(SpatialProfile profile, IEnumerable<Sample> samples)
    {
        var watch = System.Diagnostics.Stopwatch.StartNew();
        double l = 0, r = 0;
        int peak = 0, limited = 0, blocks = 0;
        short[] output = new short[480];
        foreach (var sample in samples.Take(32))
        {
            // Isolate independent attacks instead of joining unrelated pieces into a waveform.
            new SpatialEngine(profile).Render(sample.Pcm, output, sample.Event is { } e ? [e] : [], 0);
            blocks++;
            for (int i = 0; i < 480; i += 2)
            {
                int a = output[i], b = output[i + 1];
                l += a * a; r += b * b;
                int max = Math.Max(Math.Abs(a), Math.Abs(b));
                peak = Math.Max(peak, max);
                if (max > 0 && max >= (int)(16000 * profile.Strength)) limited++;
            }
        }
        int count = Math.Max(1, blocks * 240);
        return new(Math.Sqrt(l / count), Math.Sqrt(r / count), peak, limited, watch.Elapsed.TotalMicroseconds / Math.Max(1, blocks));
    }

    public sealed record LifecycleMetric(string Id,int Blocks,int Peak,double Rms,double EnvelopeError,
        double? PanError,int PeakDelayMs,double ReleaseRms);
    // Replay isolated real source histories at their measured relative times.
    // Piecewise hold follows the actual sampled data; no invented samples or
    // exact between-measurement transient claims. Complete histories only.
    public static LifecycleMetric ReplayLifecycle(SpatialProfile profile,EffectHistory h)
    {
        var engine=new SpatialEngine(profile);var output=new short[480];var zero=new short[480];
        var attribution=ContextReceipt.Replay(h);
        double[] expected=new double[(h.DurationMs+4)/5+1],measured=new double[expected.Length];
        double panError=0,panWeight=0,total=0,tail=0;
        int peak=0,n=0,at=0,peakInput=0,peakOutput=0;
        EffectPoint? last=null;int refreshed=-1000;
        for(int time=0;time<expected.Length*5+250;time+=5)
        {
            Emitter[] updates=[];
            if(time>=h.DurationMs)
            {
                if(time-5<h.DurationMs&&last!=null)updates=[new(h.Id,h.Instance,Phase.Stop,time,h.Category,last.Pan,last.Confidence,0,h.Provenance,Discovery:h.Discovery){Attribution=attribution}];
            }
            else if(at<h.Points.Length&&h.Points[at].OffsetMs<=time)
            {
                bool first=at==0;
                do{last=h.Points[at++];}while(at<h.Points.Length&&h.Points[at].OffsetMs<=time);
                updates=[new(h.Id,h.Instance,first?Phase.Start:Phase.Update,time,h.Category,last!.Pan,last.Confidence,last.Level,h.Provenance,Spectrum:last.Spectrum,Discovery:h.Discovery){Attribution=attribution}];refreshed=time;
            }
            else if(time<h.DurationMs&&last!=null&&h.Downsampled&&time-refreshed>=80)
            {
                updates=[new(h.Id,h.Instance,Phase.Start,time,h.Category,last.Pan,last.Confidence,last.Level,h.Provenance,Spectrum:last.Spectrum,Discovery:h.Discovery){Attribution=attribution}];
                refreshed=time;
            }
            engine.Render(zero,output,updates,time);
            double l=0,r=0;
            for(int i=0;i<480;i+=2){int a=output[i],b=output[i+1];l+=(double)a*a;r+=(double)b*b;peak=Math.Max(peak,Math.Max(Math.Abs(a),Math.Abs(b)));}
            double power=(l+r)/240;
            if(time<h.DurationMs&&last!=null)
            {
                int i=time/5;expected[i]=last.Level;measured[i]=Math.Sqrt(power);
                if(expected[i]>expected[peakInput])peakInput=i;
                if(measured[i]>measured[peakOutput])peakOutput=i;
                total+=power;n++;
                if(last.Pan is double direction&&last.Confidence>=.5&&l+r>0)
                {
                    double actual=(r-l)/(r+l);
                    panError+=Math.Abs(actual-direction)*last.Level;panWeight+=last.Level;
                }
            }
            else tail+=power;
        }
        double amax=expected.Max(),bmax=measured.Max();
        double err=0;
        for(int i=0;i<expected.Length;i++)
        {
            double a=amax>0?expected[i]/amax:0,b=bmax>0?measured[i]/bmax:0;
            err+=(a-b)*(a-b);
        }
        return new(h.Id,n,peak,Math.Sqrt(total/Math.Max(1,n)),Math.Sqrt(err/expected.Length),
            panWeight>0?panError/panWeight:null,(peakOutput-peakInput)*5,Math.Sqrt(tail/50));
    }

    // Conservative digital regression on an already established measured
    // effect at identical strength. Symmetric counterpart to 90% retention;
    // one PCM count protects quantization at the noise floor. A new physical
    // classification has no prior nonzero reference and is assessed by
    // semantic/independent activation gates, not artificially suppressed.
    private static bool UnjustifiedGain(int beforePeak,double beforeRms,int afterPeak,double afterRms)
        => beforePeak>0&&(afterPeak>beforePeak/.9+1||afterRms>beforeRms/.9+1);

    public static void ValidateLifecycles(SpatialProfile candidate,SpatialProfile baseline,IEnumerable<EffectHistory> histories)
    {
        // Protect established measured sources, not the first twelve
        // inventory entries (which may all be unresolved silent IDs). Keep
        // separate weak/strong representatives for a bounded offline review.
        var eligible=histories.Where(h=>h.Complete&&h.DurationMs is >=20 and <=30000&&h.Points.Length>=2&&
            !(h.Category==Sound.Unknown&&h.MetadataConflict)&&
            Eligible(h)).Take(48).ToArray();
        bool Eligible(EffectHistory h)
        {
            var e=new Emitter(h.Id,h.Instance,Phase.Start,0,h.Category,null,0,0,h.Provenance,Discovery:h.Discovery){Attribution=ContextReceipt.Replay(h)};
            var category=baseline.Classify(e).Category;
            return category is not (Sound.Unknown or Sound.Music or Sound.Dialogue or Sound.Ui)||
                category==Sound.Ui&&IntentionalUi.Allows(baseline,e);
        }
        var groups=eligible.GroupBy(h=>(h.Id,h.Provenance)).ToArray();
        static double Level(EffectHistory h)=>h.Points.Max(p=>p.Level);
        var selected=groups.Select(g=>g.MinBy(Level)!).OrderBy(Level).Take(6)
            .Concat(groups.Select(g=>g.MaxBy(Level)!)).Concat(eligible).DistinctBy(h=>h.CaptureId);
        int measured=0;
        foreach(var h in selected)
        {
            var before=ReplayLifecycle(baseline with {Strength=.35},h);
            if(before.Peak==0)continue;
            if(++measured>12)break;
            var after=ReplayLifecycle(candidate with {Strength=.35},h);
            if(before.Peak>0&&(after.Peak<before.Peak*.9||after.Rms<before.Rms*.9))
                throw new InvalidDataException("Lifecycle lost established effect intensity: "+h.Id);
            if(UnjustifiedGain(before.Peak,before.Rms,after.Peak,after.Rms))
                throw new InvalidDataException("Lifecycle unjustified intensity increase: "+h.Id);
            if(before.Peak>100&&after.EnvelopeError>before.EnvelopeError+.05)
                throw new InvalidDataException("Lifecycle envelope regression: "+h.Id);
            if(before.Peak>100&&before.PanError is double b&&after.PanError is double a&&a>b+.1)
                throw new InvalidDataException("Lifecycle directional regression: "+h.Id);
        }
    }

    private static (double Rms,double Error,int Peak) ReplayOverlap(SpatialProfile profile,EffectHistory[] histories)
    {
        long origin=histories.Min(h=>h.SessionOffsetMs),end=histories.Max(h=>h.SessionOffsetMs+h.DurationMs);
        if(end-origin>6000)throw new InvalidDataException("Unbounded overlap history.");
        var engine=new SpatialEngine(profile);var pcm=new short[480];var zero=new short[480];
        var receipts=histories.Select(ContextReceipt.Replay).ToArray();
        var points=new int[histories.Length];var live=new EffectPoint?[histories.Length];var refreshed=new long[histories.Length];
        var target=new List<double>();var rendered=new List<double>();double total=0;int peak=0;
        for(long now=origin;now<=end+150;now+=5)
        {
            var updates=new List<Emitter>(histories.Length);double expectedPower=0;
            for(int i=0;i<histories.Length;i++)
            {
                var h=histories[i];long age=now-h.SessionOffsetMs;
                if(age<0)continue;
                if(age>=h.DurationMs)
                {
                    if(live[i]!=null){updates.Add(new(h.Id,receipts[i]==null?i+1:h.Instance,Phase.Stop,now,h.Category,null,0,0,h.Provenance));live[i]=null;}
                    continue;
                }
                if(points[i]<h.Points.Length&&h.Points[points[i]].OffsetMs<=age)
                {
                    bool first=points[i]==0;
                    do{live[i]=h.Points[points[i]++];}while(points[i]<h.Points.Length&&h.Points[points[i]].OffsetMs<=age);
                    var p=live[i]!;
                    updates.Add(new(h.Id,receipts[i]==null?i+1:h.Instance,first?Phase.Start:Phase.Update,now,h.Category,p.Pan,p.Confidence,p.Level,h.Provenance,Spectrum:p.Spectrum,Discovery:h.Discovery){Attribution=receipts[i]});refreshed[i]=now;
                }
                else if(live[i] is {} held&&h.Downsampled&&now-refreshed[i]>=80)
                {
                    updates.Add(new(h.Id,receipts[i]==null?i+1:h.Instance,Phase.Start,now,h.Category,held.Pan,held.Confidence,held.Level,h.Provenance,Spectrum:held.Spectrum,Discovery:h.Discovery){Attribution=receipts[i]});refreshed[i]=now;
                }
                if(live[i] is {} point)expectedPower+=point.Level*point.Level;
            }
            engine.Render(zero,pcm,updates.ToArray(),now);
            double energy=0;foreach(short sample in pcm){energy+=(double)sample*sample;peak=Math.Max(peak,Math.Abs((int)sample));}
            total+=energy/240;target.Add(Math.Sqrt(expectedPower));rendered.Add(Math.Sqrt(energy/240));
        }
        double tp=target.Max(),rp=rendered.Max();
        double error=Math.Sqrt(target.Zip(rendered,(a,b)=>Math.Pow((tp>0?a/tp:0)-(rp>0?b/rp:0),2)).Average());
        return(Math.Sqrt(total/target.Count),error,peak);
    }
    public static void ValidateConcurrentLifecycles(SpatialProfile candidate,SpatialProfile baseline,IEnumerable<EffectHistory> histories)
    {
        // A session-relative clock permits actual overlap comparisons without
        // wall time or raw audio. Only already established physical effects
        // are included in the no-regression comparison.
        var groups=histories.Where(h=>h.Version>=2&&h.Complete&&h.DurationMs is >=20 and <=5000&&
            // Match the actual source identity used during replay before
            // spending any of the eight bounded overlap review slots.
            !(h.Category==Sound.Unknown&&h.MetadataConflict)&&
            (baseline.Classify(new Emitter(h.Id,h.Instance,Phase.Start,0,h.Category,null,0,.1,h.Provenance,Discovery:h.Discovery){Attribution=ContextReceipt.Replay(h)}).Category is Sound.Impact or Sound.Engine or Sound.Bright or Sound.Dig))
            .Take(48).GroupBy(h=>h.SessionId);
        int checkedCases=0;
        foreach(var group in groups)
        {
            var sorted=group.OrderBy(h=>h.SessionOffsetMs).ToArray();
            for(int i=0;i<sorted.Length&&checkedCases<8;i++)
            {
                var first=sorted[i];
                var overlap=sorted.Skip(i+1).TakeWhile(h=>h.SessionOffsetMs<first.SessionOffsetMs+first.DurationMs)
                    .Where(h=>h.SessionOffsetMs+h.DurationMs-first.SessionOffsetMs<=6000).Take(3).ToArray();
                if(overlap.Length==0)continue;
                EffectHistory[] panel=[first,..overlap];
                var before=ReplayOverlap(baseline with {Strength=.35},panel);
                // A reference-silent panel cannot demonstrate retained
                // physical intensity; do not spend a measurable case on it.
                if(before.Peak==0)continue;
                checkedCases++;
                var after=ReplayOverlap(candidate with {Strength=.35},panel);
                if(before.Peak>0&&(after.Rms<before.Rms*.9||after.Peak<before.Peak*.9)||
                    before.Peak>100&&after.Error>before.Error+.01||
                    UnjustifiedGain(before.Peak,before.Rms,after.Peak,after.Rms))
                    throw new InvalidDataException("Concurrent lifecycle envelope/intensity regression.");
            }
        }
    }

    // Explicit event labels/pans carry author-declared evidence. They are not a
    // held-out acoustic recognition corpus; do not force output for unknown audio.
    public static void ValidateObservedEvents(SpatialProfile candidate, SpatialProfile baseline, IEnumerable<Sample> samples)
    {
        foreach (var sample in samples.Take(8))
        {
            if (sample.Event is not { } ev) continue;
            var a = Replay(candidate with { Strength = .35 }, [sample]);
            var b = Replay(baseline with { Strength = .35 }, [sample]);
            var category=candidate.Classify(ev).Category;
            if ((category is Sound.Unknown or Sound.Dialogue or Sound.Music||category==Sound.Ui&&!IntentionalUi.Allows(candidate,ev))&&a.Peak!=0)
                throw new InvalidDataException("Unwanted or uncertain engine event rendered: "+ev.Id);
            if(UnjustifiedGain(b.Peak,Math.Sqrt(b.LeftRms*b.LeftRms+b.RightRms*b.RightRms),a.Peak,Math.Sqrt(a.LeftRms*a.LeftRms+a.RightRms*a.RightRms)))
                throw new InvalidDataException("Unjustified established observed event intensity increase: "+ev.Id);
            if (b.Peak > 100 && a.Peak < b.Peak * .45)
                throw new InvalidDataException($"Lost an established observed event: {ev.Id} (level {ev.Level:F5}; baseline peak {b.Peak}, candidate {a.Peak}; retain at least {Math.Ceiling(b.Peak*.45):F0}).");
            if (ev.Pan is > .7 && b.RightRms > 2 * b.LeftRms && b.Peak > 100 &&
                a.LeftRms > .8 * a.RightRms)
                throw new InvalidDataException("Lost rightward event direction: " + ev.Id);
            if (ev.Pan is < -.7 && b.LeftRms > 2 * b.RightRms && b.Peak > 100 &&
                a.RightRms > .8 * a.LeftRms)
                throw new InvalidDataException("Lost leftward event direction: " + ev.Id);
        }
    }

    // Developer-declared effect identities are valid setup evidence, not
    // measured audio. Exercise their route, level and direction conservatively
    // against the baseline without claiming actual game qualification.
    public static void ValidateDeclaredEffects(SpatialProfile candidate,SpatialProfile baseline,AuthorizedGameDescriptor? declared)
    {
        if(declared==null)return;
        foreach(var effect in declared.Effects)
            foreach(double pan in new[]{-.85,.85})
            {
                double[] spectrum=new double[EventSpectrum.Count];spectrum[effect.Category==Sound.Engine?2:8]=1;
                var ev=new Emitter(effect.Id,1,Phase.Start,0,effect.Category,pan,1,.1,AuthorizedEventFeed.Provenance(declared.Adapter),Spectrum:spectrum);
                ValidateObservedEvents(candidate,baseline,[new Sample("0",new Feature[4],new short[480],ev)]);
            }
    }

    public static bool ValidKnowledge(KnowledgeCue[]? cues) => cues==null ||
        cues.Length<=32 && cues.All(c=>c!=null && c.Key is {Length:>0 and <=48} &&
            System.Text.RegularExpressions.Regex.IsMatch(c.Key,@"\A[0-9A-F-]+\z") &&
            Enum.IsDefined(c.Band) && Enum.IsDefined(c.Category) &&
            c.Energy is >=0 and <=1 && c.Pan is >=-1 and <=1 && c.Confidence is >=0 and <=1 &&
            c.Peak is >=0 and <=16000 && c.LeftRms is >=0 and <=16000 && c.RightRms is >=0 and <=16000 &&
            (c.EventId==null && c.Provenance==null && c.Level==null && c.Spectrum==null && c.SourceName==null ||
                c.EventId!=null && ProgramGraph.ValidId(c.EventId) && c.Level is >0 and <=1 && (c.PanKnown||c.Confidence<=.25) &&
                (c.Spectrum==null || EventSpectrum.Valid(c.Spectrum)) && new EventDiscoveryMetadata(c.SourceName,null,null,null).Check() &&
                c.Provenance is "HB_DIG_V1" or "Minetest.devtest.cue-v2" or "AuthorizedFeed.Generic" or
                    "AuthorizedFeed.FmodStudio" or "AuthorizedFeed.Wwise" or "AuthorizedFeed.OpenAL" or "AuthorizedFeed.FmodEx"));

    public static KnowledgeCue[] Knowledge(SpatialProfile profile,IEnumerable<Sample> samples,KnowledgeCue[]? previous)
    {
        var fresh=new List<KnowledgeCue>();
        foreach(var sample in samples.Take(8))
        {
            int band=Signature.Strongest(sample.Bands);var f=sample.Bands[band];
            var e=sample.Event;var metrics=Replay(profile with {Strength=.35},[sample]);
            fresh.Add(new(sample.Key,e!=null?SourceBand.Event:(SourceBand)band,e?.Category??f.Class,
                Math.Round(f.Energy,4),Math.Round(e.HasValue?e.Value.Pan??0:f.Pan,3),Math.Round(e?.Confidence??f.Direct,3),
                metrics.Peak,Math.Round(metrics.LeftRms,2),Math.Round(metrics.RightRms,2),
                e?.Id,e?.Provenance,e?.Level,e?.Spectrum?.ToArray(),!e.HasValue||e.Value.Pan.HasValue,e?.Discovery?.Name));
        }
        return fresh.Concat(ValidKnowledge(previous)?previous??[]:[]).DistinctBy(x=>x.Key).Take(32).ToArray();
    }

    public static void ValidateLearnedEvents(SpatialProfile candidate,SpatialProfile baseline,KnowledgeCue[]? cues)
    {
        if(!ValidKnowledge(cues))throw new InvalidDataException("Invalid prior knowledge");
        // Rebuild only explicitly authored normalized events, not arbitrary
        // acoustic PCM from a feature signature. Prior acoustic summaries
        // guide investigation but cannot establish real source identity.
        foreach(var cue in cues??[])
        {
            if(cue.EventId==null)continue;
            var metadata=cue.SourceName is {} name?new EventDiscoveryMetadata(name,null,null,null):null;
            var ev=new Emitter(cue.EventId,1,Phase.Start,0,cue.Category,cue.PanKnown?cue.Pan:null,cue.Confidence,cue.Level!.Value,cue.Provenance!,Spectrum:cue.Spectrum,Discovery:metadata);
            ValidateObservedEvents(candidate,baseline,[new Sample(cue.Key,new Feature[4],new short[480],ev)]);
        }
    }

    // Validate the same small JSON-schema subset supplied to constrained decoding, even for alternate workers.
    public static bool Accepts(JsonElement spec, JsonElement value)
    {
        if (spec.TryGetProperty("anyOf", out var alternatives))
            return alternatives.EnumerateArray().Any(option => Accepts(option, value));
        if (spec.TryGetProperty("enum", out var choices))
            return choices.EnumerateArray().Any(option => value.ValueKind==option.ValueKind &&
                (value.ValueKind==JsonValueKind.String ? option.GetString()==value.GetString() :
                    value.ValueKind==JsonValueKind.Number&&value.TryGetInt32(out int v)&&option.TryGetInt32(out int allowed)&&v==allowed));
        return spec.GetProperty("type").GetString() switch
        {
            "object" => value.ValueKind == JsonValueKind.Object &&
                spec.GetProperty("required").EnumerateArray().All(key => value.TryGetProperty(key.GetString()!, out _)) &&
                value.EnumerateObject().All(field => spec.GetProperty("properties").TryGetProperty(field.Name, out var definition) && Accepts(definition, field.Value)),
            "array" => value.ValueKind==JsonValueKind.Array &&
                value.GetArrayLength()>=spec.GetProperty("minItems").GetInt32() &&
                value.GetArrayLength()<=spec.GetProperty("maxItems").GetInt32() &&
                value.EnumerateArray().All(element=>Accepts(spec.GetProperty("items"),element)),
            "integer" => value.ValueKind == JsonValueKind.Number && value.TryGetInt32(out _),
            "string" => value.ValueKind==JsonValueKind.String&&value.GetString() is {} str&&
                (!spec.TryGetProperty("minLength",out var min)||str.Length>=min.GetInt32())&&
                (!spec.TryGetProperty("maxLength",out var max)||str.Length<=max.GetInt32()),
            "number" => value.ValueKind == JsonValueKind.Number && value.TryGetDouble(out double result) && double.IsFinite(result),
            _ => false
        };
    }
}
