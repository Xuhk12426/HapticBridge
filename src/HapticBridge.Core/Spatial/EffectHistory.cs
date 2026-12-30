namespace HapticBridge.Core.Spatial;

// Versioned source-specific metadata. Relative times preserve timing without
// storing wall-clock timestamps. Positions are listener-relative offsets.
public sealed record EffectPoint(int OffsetMs,double Level,double? Pan,double Confidence,
    double[]? Spectrum,float[]? RelativePosition,string? Units,int Concurrent);
public sealed record EffectHistory(int Version,Guid CaptureId,string GameId,string Build,
    string? EngineVersion,string? MiddlewareVersion,string Id,long Instance,long Generation,
    Sound Category,string Provenance,int DurationMs,bool Complete,EffectPoint[] Points);

internal sealed class EffectHistoryCollector
{
    // Preallocate slots; no I/O or waiting on the renderer. Each entry retains
    // up to 128 measurements. Long effects are explicitly bounded/truncated.
    private sealed class Slot
    {
        public Emitter Identity;
        public long Start,Last;
        public int Count;
        public bool Active,Truncated;
        public readonly EffectPoint?[] Points=new EffectPoint?[128];
    }
    private readonly Slot[] slots=Enumerable.Range(0,32).Select(_=>new Slot()).ToArray();
    public void Offer(ReadOnlySpan<Emitter> events,long now,Action<EffectHistory> finish,
        Game game,AuthorizedGameDescriptor? declaration)
    {
        foreach(var s in slots)
            if(s.Active&&(now<s.Last||now-s.Last>350||now-s.Start>30000))
                Flush(s,s.Last,false,finish,game,declaration);
        foreach(var e in events[..Math.Min(events.Length,64)])
        {
            if(e.Version!=1||!ProgramGraph.ValidId(e.Id)||
               e.Category is not (Sound.Impact or Sound.Engine or Sound.Bright or Sound.Dig)||
               e.Provenance is not ("AuthorizedFeed.Generic" or "AuthorizedFeed.FmodStudio" or "AuthorizedFeed.Wwise" or "AuthorizedFeed.OpenAL")||
               e.Milliseconds>now||e.Milliseconds<now-100||e.Level is not (>=0 and <=1)||
               e.Confidence is not (>=0 and <=1)||e.Pan is not (null or >=-1 and <=1)||
               (e.Spectrum!=null&&!EventSpectrum.Valid(e.Spectrum)))continue;
            Slot? match=null,free=null;
            foreach(var slot in slots)
            {
                if(!slot.Active){free??=slot;continue;}
                if(slot.Identity.Id==e.Id&&slot.Identity.Instance==e.Instance&&slot.Identity.Generation==e.Generation&&
                    slot.Identity.Provenance==e.Provenance){match=slot;break;}
            }
            // A producer periodically reasserts Start for the same active
            // identity; only an inactive instance or a new generation starts
            // a new observed lifecycle.
            if(e.Phase==Phase.Start&&match==null)
            {
                match=free;
                if(match==null)continue;
                match.Active=true;match.Truncated=false;match.Count=0;match.Identity=e;
                match.Start=match.Last=e.Milliseconds;
            }
            if(match==null||e.Milliseconds<match.Last)continue;
            if(e.Phase==Phase.Stop){Flush(match,e.Milliseconds,true,finish,game,declaration);continue;}
            if(e.Phase is not (Phase.Start or Phase.Update))continue;
            // 10ms cadence for early transient capture; later 40ms sampling.
            int offset=(int)(e.Milliseconds-match.Start);
            match.Last=e.Milliseconds;
            int interval=offset<240?10:40;
            if(match.Count>0&&offset-match.Points[match.Count-1]!.OffsetMs<interval)continue;
            if(match.Count>=match.Points.Length){match.Truncated=true;continue;}
            float[]? relative=null;
            if(e.Position is {} p&&e.Listener is {} l&&e.Units is {Length:>0 and <=20})
            {
                var d=p-l;
                if(float.IsFinite(d.X)&&float.IsFinite(d.Y)&&float.IsFinite(d.Z)&&
                   Math.Abs(d.X)<=1e6&&Math.Abs(d.Y)<=1e6&&Math.Abs(d.Z)<=1e6)relative=[d.X,d.Y,d.Z];
            }
            int concurrent=0;foreach(var active in slots)if(active.Active)concurrent++;
            match.Points[match.Count++]=new(offset,e.Level,e.Pan,e.Confidence,e.Spectrum?.ToArray(),relative,relative==null?null:e.Units,concurrent);
        }
    }
    public void Finish(Action<EffectHistory> finish,Game game,AuthorizedGameDescriptor? declaration)
    {foreach(var slot in slots)if(slot.Active)Flush(slot,slot.Last,false,finish,game,declaration);}
    private static void Flush(Slot s,long end,bool complete,Action<EffectHistory> finish,Game game,AuthorizedGameDescriptor? declaration)
    {
            // Partial or truncated histories retain honest coverage metadata,
            // never imply that the original effect naturally stopped.
            if(s.Count>0)
                finish(new(1,Guid.NewGuid(),game.Id,game.Build,declaration?.EngineVersion,declaration?.MiddlewareVersion,
                    s.Identity.Id,s.Identity.Instance,s.Identity.Generation,s.Identity.Category,s.Identity.Provenance,
                    (int)Math.Clamp(end-s.Start,0,30000),complete&&!s.Truncated,
                    s.Points.AsSpan(0,s.Count).ToArray().Select(p=>p!).ToArray()));
            Array.Clear(s.Points,0,s.Count);s.Active=false;s.Count=0;
    }
}
