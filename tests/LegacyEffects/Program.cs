using System;
using System.Threading;
using System.IO;
using System.Linq;
using HapticBridge.AuthorizedLegacy;
class Program
{
    static int Health(string dir)
    {
        const string pulse="{\"HapticBridgeEffectsAlive\":1}";
        string metadata=Path.Combine(dir,"metadata.jsonl"),stalled=Path.Combine(dir,"stalled.jsonl");
        using(var feed=new LegacyEffectFeed(metadata))
        using(var v=feed.CreateVoice("metadata",PhysicalEffect.Impact))
        {
            feed.Pulse(true);if(!v.Update(.2,1,1,null))return 5;
            Thread.Sleep(230);feed.Pulse(true);
        }
        if(File.ReadLines(metadata).Contains(pulse))throw new Exception("metadata-only legacy Unity feed granted measured ownership");
        using(var feed=new LegacyEffectFeed(stalled))
        using(var v=feed.CreateVoice("measured",PhysicalEffect.Impact))
        {
            var spectrum=new double[14];spectrum[5]=1;
            if(!v.Update(.2,1,1,spectrum))return 6;
            Thread.Sleep(230);if(!v.Update(0,1,1,null))return 10;feed.Pulse();Thread.Sleep(230);feed.Pulse();
        }
        var rows=File.ReadAllLines(stalled);
        if(rows.Count(l=>l==pulse)!=1||Array.IndexOf(rows,pulse)>Array.FindIndex(rows,l=>l.Contains("\"Phase\":\"Start\"")))
            throw new Exception("legacy Unity measured-first heartbeat or stall expiry incorrect");
        string idle=Path.Combine(dir,"idle.jsonl");
        using(var feed=new LegacyEffectFeed(idle))using(var v=feed.CreateVoice("idle",PhysicalEffect.Impact))
        {
            feed.Pulse(true);if(!v.Update(0,1,1,null))return 7;
            var spectrum=new double[14];spectrum[5]=1;
            if(!v.Update(.2,1,1,spectrum)||!v.Update(0,1,1,null,verifiedSilence:true))return 8;
            v.Stop();Thread.Sleep(230);feed.Pulse(true);
        }
        var idleRows=File.ReadAllLines(idle);
        if(idleRows.Count(l=>l==pulse)!=2)throw new Exception("verified healthy idle or initial zero ownership incorrect");
        var firstMeasured=idleRows.First(l=>l.Contains("\"Spectrum\":"));
        if(!firstMeasured.Contains("\"Phase\":\"Start\"")||Array.IndexOf(idleRows,pulse)>Array.IndexOf(idleRows,firstMeasured))
            throw new Exception("first actual spectrum after metadata must establish new Start after ownership");
        // Deterministic mailbox pressure: keep the writer out while filling
        // all but one slot. The qualifying spectrum and ownership must fit
        // together, never leave an orphan lease if the spectrum is rejected.
        string pressure=Path.Combine(dir,"pressure.jsonl");
        using(var feed=new LegacyEffectFeed(pressure))using(var v=feed.CreateVoice("pressure",PhysicalEffect.Impact))
        {
            var gate=typeof(LegacyEffectFeed).GetField("gate",System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Instance).GetValue(feed);
            var spectrum=new double[14];spectrum[5]=1;
            lock(gate)
            {
                for(int i=0;i<127;i++)if(!v.Update(0,1,1,null))return 9;
                if(!v.Update(.2,1,1,spectrum))throw new Exception("qualifying spectrum and lease were not queued atomically");
            }
        }
        Console.WriteLine("PASS legacy Unity source ownership; actual spectrum first, stall expiry, true verified idle; no actual Unity SDK/runtime claim");
        return 0;
    }
    static int Main(string[] args)
    {
        if(args.Length==2&&args[0]=="health")return Health(args[1]);
        if(args.Length!=1)return 2;
        using(var feed=new LegacyEffectFeed(args[0]))using(var voice=feed.CreateVoice("fixture.unity.effect",PhysicalEffect.Impact))
        {
            feed.Pulse();var spectrum=new double[14];spectrum[11]=1;
            if(!voice.Update(.2,1,1,spectrum))return 3;
            spectrum[11]=0;spectrum[0]=1; // sender must own a snapshot
            Thread.Sleep(30);voice.Stop();Thread.Sleep(30);
            if(feed.Failed||feed.Dropped!=0)return 4;
        }
        Console.WriteLine("PASS portable C# 7.3 legacy managed producer; not Unity SDK/runtime");return 0;
    }
}
