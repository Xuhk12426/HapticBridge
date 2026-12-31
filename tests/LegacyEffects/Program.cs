using System;
using System.Threading;
using System.IO;
using System.Linq;
using HapticBridge.AuthorizedLegacy;
class Program
{
    // A semantic/ownership fixture requiring guaranteed admission must not
    // race the intentional nonblocking legacy TryEnter gate. Contention tests
    // below explicitly put another thread behind this same fixture-owned lock.
    static object FixtureGate(LegacyEffectFeed feed)=>typeof(LegacyEffectFeed).GetField("gate",System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Instance).GetValue(feed);
    static int Health(string dir)
    {
        const string pulse="{\"HapticBridgeEffectsAlive\":1}";
        string metadata=Path.Combine(dir,"metadata.jsonl"),stalled=Path.Combine(dir,"stalled.jsonl");
        using(var feed=new LegacyEffectFeed(metadata))
        using(var v=feed.CreateVoice("metadata",PhysicalEffect.Impact))
        {
            lock(FixtureGate(feed)){feed.Pulse(true);if(!v.Update(.2,1,1,null))return 5;}
            Thread.Sleep(230);lock(FixtureGate(feed))feed.Pulse(true);
        }
        if(File.ReadLines(metadata).Contains(pulse))throw new Exception("metadata-only legacy Unity feed granted measured ownership");
        using(var feed=new LegacyEffectFeed(stalled))
        using(var v=feed.CreateVoice("measured",PhysicalEffect.Impact))
        {
            var spectrum=new double[14];spectrum[5]=1;
            lock(FixtureGate(feed))if(!v.Update(.2,1,1,spectrum))return 6;
            Thread.Sleep(230);lock(FixtureGate(feed)){if(!v.Update(0,1,1,null))return 10;feed.Pulse();}
            Thread.Sleep(230);lock(FixtureGate(feed))feed.Pulse();
        }
        var rows=File.ReadAllLines(stalled);
        if(rows.Count(l=>l==pulse)!=1||Array.IndexOf(rows,pulse)>Array.FindIndex(rows,l=>l.Contains("\"Phase\":\"Start\"")))
            throw new Exception("legacy Unity measured-first heartbeat or stall expiry incorrect");
        string idle=Path.Combine(dir,"idle.jsonl");
        using(var feed=new LegacyEffectFeed(idle))using(var v=feed.CreateVoice("idle",PhysicalEffect.Impact))
        {
            lock(FixtureGate(feed))
            {
                feed.Pulse(true);if(!v.Update(0,1,1,null))return 7;
                var spectrum=new double[14];spectrum[5]=1;
                if(!v.Update(.2,1,1,spectrum)||!v.Update(0,1,1,null,verifiedSilence:true))return 8;
                v.Stop();
            }
            Thread.Sleep(230);lock(FixtureGate(feed))feed.Pulse(true);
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
                for(int i=0;i<95;i++)if(!v.Update(0,1,1,null))return 9;
                if(!v.Update(.2,1,1,spectrum))throw new Exception("qualifying spectrum and lease were not queued atomically");
                if(v.Update(.2,1,1,spectrum))throw new Exception("ordinary update consumed reserved Stop capacity");
            }
        }
        string terminal=Path.Combine(dir,"contended-stop.jsonl");
        using(var feed=new LegacyEffectFeed(terminal,false))
        {
            var gate=typeof(LegacyEffectFeed).GetField("gate",System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Instance).GetValue(feed);
            var spectrum=new double[14];spectrum[5]=1;
            var voice=feed.CreateDiscoveredVoice("deferred-stop","source","Unity audio object TestEmitter");
            lock(gate)if(!voice.Update(.2,1,0,spectrum))throw new Exception("Initial measurement failed");
            lock(gate)
            {
                var stopper=new Thread(()=>voice.Stop());
                stopper.Start();
                if(!stopper.Join(500))throw new Exception("Stop blocked behind writer gate");
                if(feed.Dropped!=0)throw new Exception("Actual Stop request lost under deterministic contention");
                // While the writer is still held off, queue a later event.
                // The deferred earlier Stop must not wait behind it.
                using(var another=feed.CreateVoice("later-source",PhysicalEffect.Impact))
                {
                    if(!another.Update(.2,1,0,spectrum))throw new Exception("Later measurement could not queue");
                }
            }
        }
        var terminalRows=File.ReadAllLines(terminal);
        int startIndex=Array.FindIndex(terminalRows,x=>x.Contains("\"Phase\":\"Start\""));
        int stopIndex=Array.FindIndex(terminalRows,x=>x.Contains("\"Phase\":\"Stop\""));
        int later=Array.FindIndex(terminalRows,x=>x.Contains("later-source")&&x.Contains("\"Phase\":\"Start\""));
        if(startIndex<0||stopIndex<=startIndex||later<=stopIndex||terminalRows.Contains(pulse)||!terminalRows[startIndex].Contains("Unity audio object TestEmitter"))
            throw new Exception("Deferred Stop orphaned, reordered, or partial ownership advertised");
        RuntimeSessionHealth(dir);
        RuntimeMetadata(dir);
        Console.WriteLine("PASS legacy Unity source ownership; actual spectrum first, stall expiry, true verified idle; no actual Unity SDK/runtime claim");
        return 0;
    }
    static void RuntimeSessionHealth(string dir)
    {
        const string nonce="00112233445566778899aabbccddeeff";
        const string prefix="{\"HapticBridgeRuntimeHealth\":1,\"Nonce\":\""+nonce+"\",\"Sequence\":";
        const string complete="{\"HapticBridgeEffectsAlive\":1}";
        var spectrum=new double[14];spectrum[5]=1;
        string path=Path.Combine(dir,"runtime-health.jsonl");
        long before=DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
        using(var feed=new LegacyEffectFeed(path,false,runtimeSession:nonce))
        using(var v=feed.CreateVoice("runtime",PhysicalEffect.Impact))
        {
            lock(FixtureGate(feed))
            {
                feed.RuntimeHealth(true); // merely scanning idle is not evidence
                if(!v.Update(.2,1,1,null))throw new Exception("Metadata enqueue failed");
                feed.RuntimeHealth(true);
                if(!v.Update(.2,1,1,spectrum))throw new Exception("Measurement enqueue failed");
                feed.RuntimeHealth();
                feed.RuntimeHealth(); // cadence, not event count
            }
            Thread.Sleep(270);
            lock(FixtureGate(feed))
            {
                feed.RuntimeHealth(); // stale active measurements cannot renew
                v.Stop();
                feed.RuntimeHealth(true); // genuine successful quiet scan
                feed.RuntimeHealth(true);
            }
        }
        var rows=File.ReadAllLines(path);
        var health=rows.Where(x=>x.StartsWith(prefix,StringComparison.Ordinal)).ToArray();
        if(health.Length!=2||rows.Contains(complete)||Array.IndexOf(rows,health[0])<=Array.FindIndex(rows,x=>x.Contains("\"Spectrum\":")))
            throw new Exception("Invalid runtime measurement-first health, idle or coverage semantics");
        for(int i=0;i<health.Length;i++)
        {
            string start=prefix+(i+1)+",\"UtcMilliseconds\":";
            if(!health[i].StartsWith(start,StringComparison.Ordinal))throw new Exception("Runtime health sequence is not independent");
            long time=long.Parse(health[i].Substring(start.Length).TrimEnd('}'),System.Globalization.CultureInfo.InvariantCulture);
            if(time<before||time>DateTimeOffset.UtcNow.ToUnixTimeMilliseconds())throw new Exception("Runtime scan UTC unavailable");
        }
        // A stale positive queued record is not a written measurement.
        string stale=Path.Combine(dir,"runtime-stale.jsonl");
        using(var feed=new LegacyEffectFeed(stale,false,runtimeSession:nonce))
        {
            var gate=typeof(LegacyEffectFeed).GetField("gate",System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Instance).GetValue(feed);
            using(var voice=feed.CreateVoice("stale",PhysicalEffect.Impact))
            {
                lock(gate)
                {
                    if(!voice.Update(.2,1,1,spectrum))throw new Exception("Measurement enqueue failed");
                    feed.RuntimeHealth();
                    Thread.Sleep(270);
                }
                lock(gate){voice.Stop();feed.RuntimeHealth(true);}
            }
        }
        if(File.ReadLines(stale).Any(x=>x.StartsWith(prefix,StringComparison.Ordinal)))throw new Exception("Stale measurement falsely established session health");
        // Even after real written evidence, a stalled writer must not turn
        // an old successful scan into a freshly timestamped health lease.
        string staleHealth=Path.Combine(dir,"runtime-stale-health.jsonl");
        using(var feed=new LegacyEffectFeed(staleHealth,false,runtimeSession:nonce))
        {
            using(var voice=feed.CreateVoice("measured-first",PhysicalEffect.Impact))
            {
                lock(FixtureGate(feed))if(!voice.Update(.2,1,1,spectrum))throw new Exception("Measurement enqueue failed");
                DateTime deadline=DateTime.UtcNow.AddSeconds(1);
                while(!File.ReadLines(staleHealth).Any(x=>x.Contains("\"Spectrum\":"))&&DateTime.UtcNow<deadline)Thread.Sleep(10);
                if(!File.ReadLines(staleHealth).Any(x=>x.Contains("\"Spectrum\":")))throw new Exception("Expected positive measurement never written");
                var gate=typeof(LegacyEffectFeed).GetField("gate",System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Instance).GetValue(feed);
                lock(gate){feed.RuntimeHealth(true);Thread.Sleep(150);}
            }
        }
        if(File.ReadLines(staleHealth).Any(x=>x.StartsWith(prefix,StringComparison.Ordinal)))throw new Exception("Stale scan was renewed from a blocked writer");
        string noSession=Path.Combine(dir,"runtime-no-session.jsonl");
        using(var feed=new LegacyEffectFeed(noSession,false))
        using(var voice=feed.CreateVoice("ordinary",PhysicalEffect.Impact))
        {
            lock(FixtureGate(feed))
            {if(!voice.Update(.2,1,1,spectrum))throw new Exception("Measurement enqueue failed");feed.RuntimeHealth(true);}
        }
        if(File.ReadLines(noSession).Any(x=>x.Contains("HapticBridgeRuntimeHealth")))throw new Exception("Unbound runtime health");
        foreach(var nonceOrMode in new[]{"abc",nonce.ToUpperInvariant(),nonce})
        {
            try
            {
                using(var feed=new LegacyEffectFeed(Path.Combine(dir,"invalid-runtime.jsonl"),nonceOrMode==nonce,runtimeSession:nonceOrMode))
                    throw new Exception("Invalid nonce or complete runtime ownership accepted");
            }
            catch(ArgumentException){}
        }
        Console.WriteLine("PASS reusable Unity partial session health; positive measurement written, stale rejected, idle renewal, independent sequence");
    }
    // Separate real producer process for the .NET live-reader/renderer interop.
    static int RuntimeInterop(string path,string nonce)
    {
        using(var feed=new LegacyEffectFeed(path,false,runtimeSession:nonce))
        using(var physical=feed.CreateDiscoveredVoice("runtime.physical","Physical sample"))
        using(var unwanted=feed.CreateDiscoveredVoice("runtime.unwanted","Unclassified sample"))
        {
            var spec=new double[14];spec[5]=1;
            for(int i=0;i<60;i++)
            {
                physical.Update(.2,1,1,spec);
                unwanted.Update(.7,1,-1,spec);
                feed.RuntimeHealth();
                Thread.Sleep(15);
            }
            physical.Stop();unwanted.Stop();
            for(int i=0;i<12;i++){feed.RuntimeHealth(true);Thread.Sleep(50);}
            return feed.Failed?3:0;
        }
    }
    static void RuntimeMetadata(string dir)
    {
        string path=Path.Combine(dir,"runtime-metadata.jsonl");
        var spectrum=new double[14];spectrum[5]=1;
        using(var feed=new LegacyEffectFeed(path,false))
        lock(FixtureGate(feed))
        {
            // The real stock Daggerfall SoundReader creates exactly this
            // string format. The numbers here are fixture values, not labels
            // from the gameplay qualification panel.
            using(var voice=feed.CreateDiscoveredVoice("stable.source","DaggerfallClip [Index=42, ID=8]",
                "Unity audio object Player(Clone)"))
            {
                if(!voice.Update(.2,1,.3,spectrum))throw new Exception("Named measurement enqueue failed");
            }
            using(var voice=feed.CreateDiscoveredVoice("untrusted.source","Untrusted\"JSON", "line\nbreak"))
            {
                if(!voice.Update(.2,1,.3,spectrum))throw new Exception("Rejected metadata changed acoustic measurement");
            }
            using(var voice=feed.CreateDiscoveredVoice("ordinary.source","Already  Valid","Unity audio object Ordinary"))
            {
                if(!voice.Update(.2,1,.3,spectrum))throw new Exception("Ordinary measurement enqueue failed");
            }
            using(var voice=feed.CreateDiscoveredVoice("bounded.source",new string('A',129),"[]()=,"))
            {
                if(!voice.Update(.2,1,.3,spectrum))throw new Exception("Overlong metadata changed acoustic measurement");
            }
        }
        var records=File.ReadAllLines(path);
        var named=records.First(x=>x.Contains("\"Id\":\"stable.source\"")&&x.Contains("\"Phase\":\"Start\""));
        if(!named.Contains("\"Name\":\"DaggerfallClip Index 42 ID 8\"")||
           !named.Contains("\"SourceHint\":\"Unity audio object Player Clone\"")||!named.Contains("\"Category\":\"Unknown\""))
            throw new Exception("Real clip ID formatting or source context was lost / relabeled");
        if(!records.Any(x=>x.Contains("\"Id\":\"ordinary.source\"")&&x.Contains("\"Name\":\"Already  Valid\"")))throw new Exception("Existing valid metadata changed");
        foreach(string id in new[]{"untrusted.source","bounded.source"})
        {
            var row=records.First(x=>x.Contains("\"Id\":\""+id+"\"")&&x.Contains("\"Phase\":\"Start\""));
            if(!row.Contains("\"Name\":null")||!row.Contains("\"SourceHint\":null"))throw new Exception("Unsafe or overlong metadata exported");
        }
        Console.WriteLine("PASS actual Daggerfall clip metadata format and ordinary Unity clone context without semantic labels");
    }
    static int Main(string[] args)
    {
        if(args.Length==3&&args[0]=="runtime-interop")return RuntimeInterop(args[1],args[2]);
        if(args.Length==2&&args[0]=="health")return Health(args[1]);
        if(args.Length==2&&args[0]=="single-publisher")return SinglePublisherTests.Run(args[1]);
        if(args.Length==2&&args[0]=="drop-diagnostics")return ProducerDropDiagnosticsTests.Run(args[1]);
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
