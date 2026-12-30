using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using HapticBridge.AuthorizedLegacy;

internal static class ProducerDropDiagnosticsTests
{
    static object Gate(LegacyEffectFeed f){return typeof(LegacyEffectFeed).GetField("gate",BindingFlags.Instance|BindingFlags.NonPublic).GetValue(f);}
    static void Check(bool ok,string why){if(!ok)throw new Exception(why);}
    static double[] Spectrum(){var s=new double[14];s[5]=1;return s;}
    static void Settled(LegacyEffectFeed f)
    {
        f.Dispose();Check(f.DropDiagnosticsFinal&&!f.Failed,"writer did not settle");
        int sum=0;foreach(ProducerDropReason r in Enum.GetValues(typeof(ProducerDropReason)))foreach(ProducerDropKind k in Enum.GetValues(typeof(ProducerDropKind)))sum+=f.GetDropCount(r,k);
        Check(sum==f.Dropped,"reason/phase matrix does not match aggregate");Console.WriteLine(f.DropDiagnostics());
    }
    public static int Run(string dir)
    {
        Directory.CreateDirectory(dir);
        using(var feed=new LegacyEffectFeed(Path.Combine(dir,"gate.jsonl"),false))
        {
            var voice=feed.CreateDiscoveredVoice("gate","Gate");bool accepted=true;
            lock(Gate(feed)){
                var thread=new Thread(()=>accepted=voice.Update(.2,1,0,Spectrum()));thread.Start();Check(thread.Join(500),"hot path blocked");Check(!accepted,"gate drop not forced");
            }
            Check(feed.GetDropCount(ProducerDropReason.GateUnavailable,ProducerDropKind.Start)==1,"wrong gate loss reason");Settled(feed);
        }
        using(var feed=new LegacyEffectFeed(Path.Combine(dir,"capacity.jsonl"),false))
        {
            var first=feed.CreateDiscoveredVoice("repeat","Repeat");var denied=feed.CreateDiscoveredVoice("denied","Denied");
            lock(Gate(feed)){
                for(int i=0;i<96;i++)Check(first.Update(.2,1,0,Spectrum()),"ordinary capacity below expected bound");
                Check(!denied.Update(.2,1,0,Spectrum()),"capacity loss not forced");first.Stop();
                Check(feed.GetDropCount(ProducerDropReason.QueueCapacity,ProducerDropKind.Start)==1,"wrong capacity loss reason");Check(feed.QueueHighWater==97,"reserved Stop slot not tracked");
            }
            Settled(feed);
        }
        using(var feed=new LegacyEffectFeed(Path.Combine(dir,"age.jsonl"),false,"Generic",new string('a',32)))
        {
            var voice=feed.CreateDiscoveredVoice("stale","Stale");
            lock(Gate(feed)){Check(voice.Update(.2,1,0,Spectrum()),"stale Start not queued");feed.RuntimeHealth(true);Thread.Sleep(250);voice.Stop();}
            Settled(feed);Check(feed.GetDropCount(ProducerDropReason.WriterAge,ProducerDropKind.Start)==1,"stale Start reason absent");
            Check(feed.GetDropCount(ProducerDropReason.WriterAge,ProducerDropKind.RuntimeHealth)==1,"stale health reason absent");
            var rows=File.ReadAllLines(Path.Combine(dir,"age.jsonl"));Check(!rows.Any(x=>x.Contains("HapticBridgeRuntimeHealth")),"stale health marker must not renew ownership");
            Console.WriteLine("Age fixture emitted Stop without Start="+(rows.Any(x=>x.Contains("\"Phase\":\"Stop\""))&&!rows.Any(x=>x.Contains("\"Phase\":\"Start\""))));
        }
        using(var feed=new LegacyEffectFeed(Path.Combine(dir,"terminal.jsonl"),false))
        {
            var voices=new LegacyEffectFeed.Voice[65];
            lock(Gate(feed)){
                for(int i=0;i<voices.Length;i++){voices[i]=feed.CreateDiscoveredVoice("mailbox."+i,"Mailbox");Check(voices[i].Update(.2,1,0,Spectrum()),"terminal setup failed");}
                var stopper=new Thread(()=>{foreach(var v in voices)v.Stop();});stopper.Start();Check(stopper.Join(500),"contended terminal path blocked");
                Check(feed.TerminalMailboxHighWater==64,"mailbox capacity mismatch");Check(feed.GetDropCount(ProducerDropReason.TerminalMailboxCapacity,ProducerDropKind.Stop)==1,"wrong terminal drop reason");
            }
            Settled(feed);
        }
        Console.WriteLine("PASS reason-specific producer loss diagnostics");return 0;
    }
}
