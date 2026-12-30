using System;
using System.Collections.Generic;

namespace HapticBridge.AuthorizedUnity
{
    // Research diagnostics only. No conversion to SourceHint or any persistent
    // routing/classification evidence. Revision is monotonic for this session.
    internal enum AuthoredSlotState { Unobserved, MatchedNumericArgument, UnknownArgument, Conflict }
    internal sealed class AuthoredSlotClaim
    {
        internal readonly AuthoredSlotState State;
        internal readonly long Revision;
        internal readonly object Loader;
        internal readonly int Value;
        internal readonly string Label;
        internal AuthoredSlotClaim(AuthoredSlotState state,long revision,object loader,int value,string label)
        {State=state;Revision=revision;Loader=loader;Value=value;Label=label;}
    }
    // Slot observation is weak and scoped to the actual managed object returned
    // by a naturally invoked loader. Never join by name or numerical ID alone.
    internal sealed class AuthoredClipClaims<T> where T:class
    {
        readonly Dictionary<int,Entry> claims=new Dictionary<int,Entry>();
        readonly Func<T,bool> alive;
        readonly int maximum;
        long revision;
        sealed class Entry { internal WeakReference Ref;internal WeakReference Receiver;internal AuthoredSlotClaim Claim; }
        internal AuthoredClipClaims(int maximum,Func<T,bool> alive)
        {if(maximum<1||alive==null)throw new ArgumentException();this.maximum=maximum;this.alive=alive;}
        AuthoredSlotClaim New(AuthoredSlotState state,object loader,int value,string label)
        { return new AuthoredSlotClaim(state,++revision,loader,value,label); }
        internal AuthoredSlotClaim Offer(int id,T clip,object loader,int value,string label,object receiver=null)
        {
            if(!alive(clip)||loader==null)return null;
            Entry old;
            if(claims.TryGetValue(id,out old))
            {
                var prior=old.Ref.Target as T;
                if(ReferenceEquals(prior,clip))
                {
                    if(old.Claim.State==AuthoredSlotState.Conflict)return null;
                    if(!Equals(old.Claim.Loader,loader)||old.Claim.Value!=value||old.Claim.Label!=label||
                        (old.Receiver!=null&&(old.Receiver.Target==null||!ReferenceEquals(old.Receiver.Target,receiver)))||
                        (old.Receiver==null&&receiver!=null))
                    {old.Claim=New(AuthoredSlotState.Conflict,null,0,null);return old.Claim;}
                    return null;
                }
                // A different still-live wrapper cannot inherit a claim.
                if(alive(prior))
                {
                    if(old.Claim.State==AuthoredSlotState.Conflict)return null;
                    old.Claim=New(AuthoredSlotState.Conflict,null,0,null);return old.Claim;
                }
                claims.Remove(id);
            }
            if(claims.Count>=maximum)
            {
                var expired=new List<int>();foreach(var kv in claims)if(!alive(kv.Value.Ref.Target as T))expired.Add(kv.Key);
                foreach(int k in expired)claims.Remove(k);
            }
            if(claims.Count>=maximum)return null;
            var claim=New(label==null?AuthoredSlotState.UnknownArgument:AuthoredSlotState.MatchedNumericArgument,loader,value,label);
            claims[id]=new Entry{Ref=new WeakReference(clip),Receiver=receiver==null?null:new WeakReference(receiver),Claim=claim};
            return claim;
        }
        internal AuthoredSlotClaim Lookup(int id,T clip)
        {
            Entry entry;
            if(!alive(clip)||!claims.TryGetValue(id,out entry)||!ReferenceEquals(entry.Ref.Target,clip))return null;
            return entry.Claim;
        }
        internal void Clear(){claims.Clear();}
    }
}
