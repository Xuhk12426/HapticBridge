// Main-thread-only tracker for sources known to have used overlapping
// PlayOneShot playback. Unity Object identity isn't just a reusable int.
// Retain a bounded managed wrapper while the native object is alive so its
// public fake-null/native equality can prove destruction or ID reuse.
// WeakReference alone cannot tell collected-wrapper from destroyed-native
// and would either mix unsafe sources or wrongly keep historical IDs.
using System;
using System.Collections.Generic;

namespace HapticBridge.AuthorizedUnity
{
    internal sealed class SharedSourceTracker<T> where T:class
    {
        readonly Dictionary<int,T> live=new Dictionary<int,T>();
        readonly List<int> destroyed=new List<int>();
        readonly int maximum;
        readonly Func<T,bool> alive;
        readonly Func<T,T,bool> sameNative;
        public SharedSourceTracker(int maximum,Func<T,bool> alive,Func<T,T,bool> sameNative)
        {
            if(maximum<1||alive==null||sameNative==null)throw new ArgumentException("Invalid shared-source tracker");
            this.maximum=maximum;this.alive=alive;this.sameNative=sameNative;
        }
        public int Count{get{return live.Count;}}
        public bool Contains(int id,T source)
        {
            T prior;
            if(!live.TryGetValue(id,out prior))return false;
            if(!alive(prior))
            {
                // Retained wrapper + public fake-null proves destruction.
                live.Remove(id);return false;
            }
            if(!alive(source))return false;
            if(!sameNative(prior,source))
                throw new InvalidOperationException("Conflicting live native source identity.");
            return true;
        }
        public bool TryMark(int id,T source)
        {
            if(!alive(source))return false;
            if(Contains(id,source))return true; // repeated use at exact cap is fine
            if(live.Count>=maximum)PruneDestroyed();
            if(live.Count>=maximum)return false; // refuse unsafe new source
            live.Add(id,source);return true;
        }
        public void PruneDestroyed()
        {
            destroyed.Clear();
            foreach(var pair in live)if(!alive(pair.Value))destroyed.Add(pair.Key);
            foreach(int id in destroyed)live.Remove(id);
            destroyed.Clear();
        }
        public void Clear(){live.Clear();destroyed.Clear();}
    }
}
