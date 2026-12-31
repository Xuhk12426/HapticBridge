using System.Numerics;

namespace HapticBridge.Core.Spatial;

// Versioned source-specific metadata. Relative times preserve timing without
// storing wall-clock timestamps. Positions are listener-relative offsets.
public sealed record EffectPoint(int OffsetMs,double Level,double? Pan,double Confidence,
    double[]? Spectrum,float[]? RelativePosition,string? Units,int Concurrent);
public sealed record EffectHistory(int Version,Guid CaptureId,string GameId,string Build,
    string? EngineVersion,string? MiddlewareVersion,string Id,long Instance,long Generation,
    Sound Category,string Provenance,int DurationMs,bool Complete,EffectPoint[] Points,EventDiscoveryMetadata? Discovery=null,
    bool Downsampled=false,Guid SessionId=default,long SessionOffsetMs=0,
    [property:System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingDefault)] bool MetadataConflict=false,
    [property:System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)] string? RuntimeAdapterFingerprint=null,
    [property:System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)] RuntimeContext? Context=null);

internal sealed class EffectHistoryCollector
{
    // Fixed producer/pending pool, created before starting capture. The
    // callback owns only active slots; completed slots are transferred to the
    // asynchronous writer without copying, serialization or allocation.
    private struct RawPoint
    {
        public int OffsetMs,Concurrent;
        public double Level,Confidence;
        public double? Pan;
        public bool HasSpectrum;
        public Vector3? Relative;
        public string? Units;
        public void Read(int offset,Emitter e,Vector3? relative,int concurrent,Span<double> spectrum)
        {
            OffsetMs=offset;Level=e.Level;Pan=e.Pan;Confidence=e.Confidence;
            HasSpectrum=e.Spectrum!=null;
            if(HasSpectrum)e.Spectrum!.AsSpan().CopyTo(spectrum);
            Relative=relative;Units=relative.HasValue?e.Units:null;Concurrent=concurrent;
        }
        public EffectPoint Materialize(ReadOnlySpan<double> spectrum)=>new(OffsetMs,Level,Pan,Confidence,HasSpectrum?spectrum.ToArray():null,
            Relative is {} v?[v.X,v.Y,v.Z]:null,Units,Concurrent);
    }
    internal sealed class Slot
    {
        // 0 free, 1 active (renderer), 2 pending (writer).
        private int state;
        public int State=>Volatile.Read(ref state);
        public Emitter Identity;
        public long Start,Last,SessionOffset;
        public int Count,Interval,Duration;
        private int bucketBegin;
        public bool Truncated,Downsampled,Complete,AddedThisOffer,MetadataConflict;
        public Guid Session;
        private long revision;
        private readonly RawPoint[] points=new RawPoint[128];
        private readonly double[] spectra=new double[128*EventSpectrum.Count];
        private Span<double> SpectrumAt(int i)=>spectra.AsSpan(i*EventSpectrum.Count,EventSpectrum.Count);
        private Game? game;
        private ObservationSourceVersions? declaration;
        public bool TryStart(Emitter identity)
        {
            if(Interlocked.CompareExchange(ref state,1,0)!=0)return false;
            Identity=identity;revision=0;Start=Last=identity.Milliseconds;Count=0;Interval=40;bucketBegin=0;Truncated=Downsampled=AddedThisOffer=MetadataConflict=false;
            return true;
        }
        public void Add(Emitter e,Vector3? relative,int concurrent)
        {
            int offset=(int)(e.Milliseconds-Start);Last=e.Milliseconds;
            ObserveMetadata(e);
            // Preserve every 5 ms attack observation, then compact longer
            // histories. If a transient falls in a coarser interval, retain
            // its actual time/level/spectrum rather than dropping it.
            int interval=offset<240?5:Interval;
            bool sameAttackRegion=(offset<240)==(bucketBegin<240);
            if(Count>0&&sameAttackRegion&&offset-bucketBegin<interval)
            {
                int last=Count-1;
                if(offset>=points[last].OffsetMs&&e.Level>points[last].Level)
                {
                    points[last].Read(offset,e,relative,concurrent,SpectrumAt(last));
                    AddedThisOffer=true;Downsampled=true;
                }
                return;
            }
            if(Count>=points.Length)
            {
                int keep=0;while(keep<Count&&points[keep].OffsetMs<240)keep++;
                if(keep>=96){Truncated=true;return;}
                int write=keep;
                for(int n=keep;n<Count;n+=2)
                {
                    int source=n+1<Count&&points[n+1].Level>points[n].Level?n+1:n;
                    if(source!=write){points[write]=points[source];if(points[source].HasSpectrum)SpectrumAt(source).CopyTo(SpectrumAt(write));}
                    write++;
                }
                Count=write;Interval=Math.Min(640,Interval*2);Downsampled=true;
            }
            bucketBegin=offset;points[Count].Read(offset,e,relative,concurrent,SpectrumAt(Count));Count++;AddedThisOffer=true;
        }
        public void ObserveMetadata(Emitter e)
        {
            Downsampled|=e.Coalesced;
            if(e.Attribution is {} receipt)
            {
                if(!receipt.Available||Identity.Attribution?.Binding!=receipt.Binding||receipt.Context.Revision<=revision||
                    Identity.Attribution.Context.Scope!=receipt.Context.Scope)MetadataConflict=true;
                revision=receipt.Context.Revision;
                Identity=Identity with {Attribution=receipt};
            }
            else if(Identity.Attribution!=null)MetadataConflict=true;
            // The SDK can supply descriptive metadata later than its Start
            // callback. Retain real enrichment, but don't silently replace
            // an explicit contradictory source identity within one lifecycle.
            if(e.Discovery is {} current)
            {
                if(Identity.Discovery is {} first)
                {
                    if(Contrary(first.Name,current.Name)||Contrary(first.Bus,current.Bus)||Contrary(first.SourceHint,current.SourceHint)||
                        first.StableIdentity!=null&&current.StableIdentity!=null&&first.StableIdentity!=current.StableIdentity)MetadataConflict=true;
                    if(first.Name==null&&current.Name!=null||first.Bus==null&&current.Bus!=null||
                        first.SourceHint==null&&current.SourceHint!=null||first.Spatial==null&&current.Spatial!=null||first.StableIdentity==null&&current.StableIdentity!=null)
                        Identity=Identity with {Discovery=first with {Name=first.Name??current.Name,Bus=first.Bus??current.Bus,
                            SourceHint=first.SourceHint??current.SourceHint,Spatial=first.Spatial??current.Spatial,StableIdentity=first.StableIdentity??current.StableIdentity}};
                }
                else Identity=Identity with {Discovery=current};
            }
            static bool Contrary(string? previous,string? current)=>previous!=null&&current!=null&&
                !previous.Equals(current,StringComparison.OrdinalIgnoreCase);
        }
        public void SetBatchConcurrency(int count)
        {if(AddedThisOffer&&Count>0)points[Count-1].Concurrent=Math.Clamp(count,1,32);AddedThisOffer=false;}
        public void Transfer(long end,bool complete,Guid session,long origin,Game owner,ObservationSourceVersions? declared)
        {
            // Freeze the decision at the end of the observed lifecycle.
            // A later normal shutdown may revoke queued playback authority
            // before the background writer serializes a completed voice.
            MetadataConflict|=Identity.Attribution is {Available:false};
            Duration=(int)Math.Clamp(end-Start,0,30000);Complete=complete&&!Truncated;
            Session=session;SessionOffset=Math.Clamp(Start-origin,0,43200000);
            game=owner;declaration=declared;
            Volatile.Write(ref state,2);
        }
        public EffectHistory Materialize()
        {
            var owner=game??throw new InvalidOperationException("History is not owned by writer.");
            var output=new EffectPoint[Count];
            for(int i=0;i<Count;i++)output[i]=points[i].Materialize(SpectrumAt(i));
            var receipt=Identity.Attribution;
            return new(receipt!=null?5:declaration?.RuntimeAdapterFingerprint!=null?4:3,Guid.NewGuid(),owner.Id,owner.Build,declaration?.EngineVersion,declaration?.MiddlewareVersion,
                Identity.Id,Identity.Instance,Identity.Generation,Identity.Category,Identity.Provenance,Duration,Complete,
                output,Identity.Discovery,Downsampled,receipt?.Context.Scope.Session??Session,SessionOffset,
                MetadataConflict||receipt?.Lease.Conflicted==true,declaration?.RuntimeAdapterFingerprint,receipt?.Context);
        }
        public void Release()
        {
            Identity=default;game=null;declaration=null;Count=0;
            Volatile.Write(ref state,0);
        }
    }
    // Up to 32 live identities, plus room for an entire simultaneous stop
    // burst while the disk writer owns the completed histories.
    private readonly Slot[] slots=Enumerable.Range(0,64).Select(_=>new Slot()).ToArray();
    private Guid sessionId=Guid.NewGuid();
    private long sessionOrigin=-1;
    public int Dropped {get;private set;}
    public void Offer(ReadOnlySpan<Emitter> events,long now,Func<Slot,bool> finish,Game game,ObservationSourceVersions? declaration)
    {
        if(sessionOrigin<0&&events.Length>0)
        {
            sessionOrigin=now;
            foreach(var e in events)if(e.Milliseconds>=0&&e.Milliseconds>=now-100&&e.Milliseconds<sessionOrigin)sessionOrigin=e.Milliseconds;
        }
        if(sessionOrigin>=0&&(now<sessionOrigin||now-sessionOrigin>43200000))
        {
            Finish(finish,game,declaration);sessionOrigin=now;sessionId=Guid.NewGuid();
        }
        int activeCount=0;
        foreach(var slot in slots)
        {
            if(slot.State!=1)continue;
            slot.AddedThisOffer=false;
            if(now<slot.Last||now-slot.Last>350||now-slot.Start>30000)Flush(slot,slot.Last,false,finish,game,declaration);
            else activeCount++;
        }
        if(events.Length>64)Dropped+=events.Length-64;
        foreach(var e in events[..Math.Min(events.Length,64)])
        {
            if(e.Version!=1||!Enum.IsDefined(e.Category)||!ProgramGraph.ValidId(e.Id)||
               (e.Category is not (Sound.Impact or Sound.Engine or Sound.Bright or Sound.Dig)&&!(e.Discovery is {} meta&&meta.Check()))||
               e.Provenance is not ("AuthorizedFeed.Generic" or "AuthorizedFeed.FmodStudio" or "AuthorizedFeed.Wwise" or "AuthorizedFeed.OpenAL" or "AuthorizedFeed.FmodEx")||
               e.Milliseconds>now||e.Milliseconds<now-100||e.Level is not (>=0 and <=1)||
               e.Confidence is not (>=0 and <=1)||e.Pan is not (null or >=-1 and <=1)||
               (e.Spectrum!=null&&!EventSpectrum.Valid(e.Spectrum)))continue;
            Slot? match=null,free=null;
            foreach(var slot in slots)
            {
                int state=slot.State;
                if(state==0){free??=slot;continue;}
                if(state!=1)continue;
                if(slot.Identity.Id==e.Id&&slot.Identity.Instance==e.Instance&&slot.Identity.Generation==e.Generation&&
                    slot.Identity.Provenance==e.Provenance){match=slot;break;}
            }
            // Repeated authoritative Start is a heartbeat, not a new voice.
            if(e.Phase==Phase.Start&&match==null)
            {
                if(activeCount>=32||free==null||!free.TryStart(e)){Dropped++;continue;}
                match=free;activeCount++;
            }
            if(match==null||e.Milliseconds<match.Last)continue;
            if(e.Phase==Phase.Stop){match.ObserveMetadata(e);Flush(match,e.Milliseconds,true,finish,game,declaration);activeCount--;continue;}
            if(e.Phase is not (Phase.Start or Phase.Update))continue;
            Vector3? relative=null;
            if(e.Position is {} p&&e.Listener is {} l&&e.Units is {Length:>0 and <=20})
            {
                var d=p-l;
                if(float.IsFinite(d.X)&&float.IsFinite(d.Y)&&float.IsFinite(d.Z)&&
                   Math.Abs(d.X)<=1e6&&Math.Abs(d.Y)<=1e6&&Math.Abs(d.Z)<=1e6)relative=d;
            }
            match.Add(e,relative,activeCount);
        }
        // An event array is consumed as one render batch. Live samples share
        // its end-of-batch active count, not the arbitrary arrival order.
        foreach(var slot in slots)if(slot.State==1)slot.SetBatchConcurrency(activeCount);
    }
    public void Finish(Func<Slot,bool> finish,Game game,ObservationSourceVersions? declaration)
    {foreach(var slot in slots)if(slot.State==1)Flush(slot,slot.Last,false,finish,game,declaration);}
    private void Flush(Slot slot,long end,bool complete,Func<Slot,bool> finish,Game game,ObservationSourceVersions? declaration)
    {
        if(slot.Count==0){slot.Release();return;}
        slot.Transfer(end,complete,sessionId,sessionOrigin,game,declaration);
        if(!finish(slot))slot.Release();
    }
}
