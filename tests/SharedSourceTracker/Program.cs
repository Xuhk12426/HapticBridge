// Pure C# 7.3 fixture models Unity native identity and fake-null destruction.
// It does not assert Unity runtime behavior or audio qualification.
using System;
using HapticBridge.AuthorizedUnity;
class Check
{
    sealed class Native { public bool Alive=true;public bool Active=true; }
    sealed class Source { public Native Native; }
    static void Assert(bool b,string what){if(!b)throw new Exception(what);}
    static Source New(){return new Source{Native=new Native()};}
    static void Main()
    {
        var tracker=new SharedSourceTracker<Source>(8,s=>s!=null&&s.Native.Alive,(a,b)=>ReferenceEquals(a.Native,b.Native));
        var first=New();
        Assert(tracker.TryMark(7,first),"First shared source");
        // A second managed wrapper over same native identity remains shared.
        Assert(tracker.Contains(7,new Source{Native=first.Native}),"Wrapper recreation not shared");
        first.Native.Active=false;
        tracker.PruneDestroyed();
        Assert(tracker.Contains(7,first),"Inactive source accidentally pruned");
        // Native Destroy is independent of retained managed wrapper.
        first.Native.Alive=false;
        var reused=New();
        Assert(!tracker.Contains(7,reused),"Destroyed source ID reused incorrectly");
        Assert(tracker.TryMark(7,reused),"Reused identity not marked by real shot");
        try{
            tracker.Contains(7,New());throw new Exception("Conflicting live identity accepted");
        }catch(InvalidOperationException){}
        Assert(tracker.Contains(7,reused),"Conflicting identity released existing shared source");
        reused.Native.Alive=false;
        for(int i=0;i<5000;i++)
        {
            var source=New();
            Assert(tracker.TryMark(100+i,source),"True live count overflowed due to historical IDs");
            source.Native.Alive=false;
            if(i%19==0)tracker.PruneDestroyed();
        }
        tracker.PruneDestroyed();Assert(tracker.Count==0,"Retained historical IDs");
        var active=new Source[8];
        for(int i=0;i<active.Length;i++){active[i]=New();Assert(tracker.TryMark(i,active[i]),"Bound live count");}
        Assert(tracker.Count==8&&tracker.TryMark(0,active[0]),"Repeated use failed at exact capacity");
        Assert(!tracker.TryMark(9,New()),"True live overflow accepted");
        active[3].Native.Alive=false;
        Assert(tracker.TryMark(9,New())&&tracker.Count==8,"Destroyed entry did not free capacity");
        tracker.Clear();Assert(tracker.Count==0,"Tracker not cleared");
        Console.WriteLine("Shared-source lifetime: PASS (5000 historical, reused ID, inactive source, conflict, repeated/live capacity)");
    }
}
