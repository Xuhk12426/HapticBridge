using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace HapticBridge.Core.Spatial;

// A contract with an explicitly selected adapter, not attestation by the JSON
// sender. Never send the launch token or the runtime ownership nonce here.
public sealed record RuntimeContextScope(string GameId,string Build,EventAdapter Adapter,string Fingerprint,Guid Session)
{
    public static RuntimeContextScope ForLaunch(Game game,RuntimeSourceIdentity runtime,Guid launch)
    {
        if(!runtime.Matches(game)||launch==Guid.Empty)throw new ArgumentException("Invalid authorized runtime launch.");
        var digest=SHA256.HashData(Encoding.ASCII.GetBytes("HB-context-v1/"+launch.ToString("N")));
        return new(game.Id,game.Build,runtime.Adapter,runtime.AdapterFingerprint,new Guid(digest.AsSpan(0,16)));
    }
}

// Full, directly observed relations only. DescriptorType + Member is the
// typed argument actually attached to playback, never a numeric reverse
// lookup. Caller and owner are diagnostic even on a verified direct edge.
public enum RuntimeLink { PlaybackObject=1, DescriptorArgument, SourceDescriptor }
public sealed record RuntimeRelations(RuntimeLink Link,string? DescriptorType,string? Member,string? Caller,string? MixerBus,string? OwnerType)
{
    internal bool Valid()
    {
        static bool Symbol(string? value)=>value==null||value.Length is >0 and <=96&&
            value.Split('.').All(s=>s.Length>0&&char.IsAsciiLetter(s[0])&&s.All(c=>char.IsAsciiLetterOrDigit(c)||c=='_'));
        return Enum.IsDefined(Link)&&(Link==RuntimeLink.PlaybackObject)==(DescriptorType==null)&&
            (DescriptorType!=null||Caller!=null||MixerBus!=null||OwnerType!=null)&&
            (DescriptorType==null)==(Member==null)&&Symbol(DescriptorType)&&Symbol(Member)&&Symbol(Caller)&&Symbol(OwnerType)&&
            (MixerBus==null||MixerBus.Length is >0 and <=96&&MixerBus.All(c=>char.IsAsciiLetterOrDigit(c)||c is ' ' or '/' or '_' or '-'));
    }
}

public sealed record RuntimeContext(int Version,RuntimeContextScope Scope,string StableId,long Instance,long Revision,RuntimeRelations? Relations)
{
    internal bool Matches(string game,string build,EventAdapter adapter,string? fingerprint,Guid session,string id,long instance,string? stable)
        =>Version==1&&Revision>0&&Scope!=null&&Scope.GameId==game&&Scope.Build==build&&Scope.Adapter==adapter&&
          Scope.Fingerprint==fingerprint&&fingerprint!=null&&Scope.Session==session&&session!=Guid.Empty&&
          StableId==id&&stable==id&&Instance==instance&&instance>0&&(Relations==null||Relations.Valid());

    // No revision, instance or session in the reusable binding. Validate those
    // on each launch. Compute off the audio thread, including on offline replay.
    internal string Binding(EventDiscoveryMetadata? discovery)=>Convert.ToHexString(SHA256.HashData(
        JsonSerializer.SerializeToUtf8Bytes(new {Version,Scope.GameId,Scope.Build,Scope.Adapter,Scope.Fingerprint,StableId,Relations,discovery})));
}

internal sealed class ContextLease(ContextLease? parent=null)
{
    private int revoked;
    internal bool Revoked=>Volatile.Read(ref revoked)!=0||parent?.Revoked==true;
    // Local revocation marks negative source evidence. Parent revocation is
    // ordinary launch teardown; it must not contaminate completed histories.
    internal bool Conflicted=>Volatile.Read(ref revoked)!=0;
    internal void Revoke()=>Interlocked.Exchange(ref revoked,1);
}

internal sealed record ContextReceipt(RuntimeContext Context,string Binding,ContextLease Lease)
{
    internal bool Available=>!Lease.Revoked&&Context.Relations!=null;
    internal static ContextReceipt? Replay(EffectHistory h)
        =>h.Context is {} c&&!h.MetadataConflict&&h.Complete?new(c,c.Binding(h.Discovery),new()):null;
}

// Single background reader. Never evict a live revision watermark to admit
// another source. New v4 instances are strictly increasing within a launch.
// Repeated Start is a refresh. A missing first edge cannot be filled in later.
internal sealed class ContextReader(RuntimeContextScope scope)
{
    private sealed record Active(ContextReceipt Receipt,long Utc);
    private readonly Dictionary<long,Active> active=new();
    private readonly Dictionary<string,(string Binding,ContextLease Lease)> sources=new(StringComparer.Ordinal);
    private long highInstance,highSequence;
    private readonly ContextLease launch=new();
    internal void Close()=>launch.Revoke();
    internal void Invalidate()
    {
        foreach(var state in active.Values)state.Receipt.Lease.Revoke();
        active.Clear();
    }
    internal void Legacy(ref Emitter e)
    {
        if(!active.TryGetValue(e.Instance,out var old))return;
        old.Receipt.Lease.Revoke();
        // Never fall back to a legacy discovered mapping mid-voice.
        if(e.Category==Sound.Unknown)e=e with {Attribution=old.Receipt};
        if(e.Phase==Phase.Stop)active.Remove(e.Instance);
    }
    internal bool Accept(RuntimeContext c,long utc,long now,long sequence,ref Emitter e,long after)
    {
        if(launch.Revoked||!c.Matches(scope.GameId,scope.Build,scope.Adapter,scope.Fingerprint,scope.Session,e.Id,e.Instance,e.Discovery?.StableIdentity))return false;
        active.TryGetValue(e.Instance,out var old);
        if(sequence<=Math.Max(highSequence,after))
        {
            if(old!=null&&c.Revision==old.Receipt.Context.Revision&&c.Binding(e.Discovery)!=old.Receipt.Binding)
                old.Receipt.Lease.Revoke();
            return false;
        }
        if(utc<now-100||utc>now+100)
        {
            old?.Receipt.Lease.Revoke();
            return false;
        }
        string binding=c.Binding(e.Discovery);
        if(old==null)
        {
            if(e.Phase!=Phase.Start||c.Revision!=1||e.Instance<=highInstance)return false;
            if(active.Count>=64)
            {
                // Retire abandoned voices with the collector's timeout. The
                // launch watermark still prevents resurrection after removal.
                foreach(var pair in active.Where(p=>now-p.Value.Utc>350).ToArray())
                {
                    pair.Value.Receipt.Lease.Revoke();
                    active.Remove(pair.Key);
                }
                if(active.Count>=64)return false;
            }
            highInstance=e.Instance;
        }
        else
        {
            if(old.Receipt.Context.StableId!=e.Id){old.Receipt.Lease.Revoke();return false;}
            if(old.Receipt.Binding!=binding||utc-old.Utc>350)old.Receipt.Lease.Revoke();
            // Per-instance revisions prove that every context snapshot in
            // the voice was observed. A jump can hide a changed or missing
            // descriptor even if the current binding equals the old one.
            // Consume the diagnostic packet but revoke shared certainty.
            if(c.Revision>old.Receipt.Context.Revision&&
                c.Revision-old.Receipt.Context.Revision!=1)old.Receipt.Lease.Revoke();
            if(c.Revision<=old.Receipt.Context.Revision||utc<old.Utc)
            {
                if(e.Phase==Phase.Stop)old.Receipt.Lease.Revoke();
                return false;
            }
        }
        if(!sources.TryGetValue(e.Id,out var source))
        {
            if(sources.Count>=1024)return false;
            sources[e.Id]=source=(binding,new(launch));
        }
        // Shared identity evidence can be contradicted by a second voice.
        // Do not silently restore it by evicting the first active instance.
        if(source.Binding!=binding)source.Lease.Revoke();
        highSequence=sequence;
        var receipt=new ContextReceipt(c,binding,source.Lease);
        if(c.Relations==null||c.Relations.MixerBus is {} bus&&e.Discovery?.Bus is {} reported&&
            !bus.Equals(reported,StringComparison.OrdinalIgnoreCase))receipt.Lease.Revoke();
        if(e.Phase==Phase.Stop)active.Remove(e.Instance);
        else active[e.Instance]=new(receipt,utc);
        e=e with {Attribution=receipt,Milliseconds=e.Milliseconds-Math.Max(0,now-utc)};
        return true;
    }
}
