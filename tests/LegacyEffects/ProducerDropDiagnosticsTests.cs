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
            Check(feed.AttemptedRecords==1&&feed.AcceptedRecords==0&&feed.UnavailableAdmissions==0&&feed.WrongPublisherCalls==0,"ordinary gate refusal and attempted denominator");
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
            Check(feed.AttemptedRecords==98&&feed.AcceptedRecords==97&&feed.UnavailableAdmissions==0&&feed.WrongPublisherCalls==0&&feed.GetAcceptedRecordCount(ProducerDropKind.Stop)==1,"ordinary capacity and reserved stop denominator");
        }
        using(var feed=new LegacyEffectFeed(Path.Combine(dir,"age.jsonl"),false,"Generic",new string('a',32)))
        {
            var voice=feed.CreateDiscoveredVoice("stale","Stale");
            lock(Gate(feed)){Check(voice.Update(.2,1,0,Spectrum()),"stale Start not queued");feed.RuntimeHealth(true);Thread.Sleep(250);voice.Stop();}
            Settled(feed);Check(feed.GetDropCount(ProducerDropReason.WriterAge,ProducerDropKind.Start)==1,"stale Start reason absent");
            Check(feed.GetDropCount(ProducerDropReason.WriterAge,ProducerDropKind.RuntimeHealth)==1,"stale health reason absent");
            var rows=File.ReadAllLines(Path.Combine(dir,"age.jsonl"));Check(!rows.Any(x=>x.Contains("HapticBridgeRuntimeHealth")),"stale health marker must not renew ownership");
            Check(!rows.Any(x=>x.Contains("\"Phase\":\"Stop\"")||x.Contains("\"Phase\":\"Start\"")),"aged Start must not leave orphan terminal");
            Check(feed.GetDropCount(ProducerDropReason.WriterOrphan,ProducerDropKind.Stop)==1,"orphan terminal counter missing");
            Check(feed.AttemptedRecords==3&&feed.AcceptedRecords==3&&feed.UnavailableAdmissions==0&&feed.Dropped==3,"accepted then writer losses must not be called admission refusal");
        }
        using(var feed=new LegacyEffectFeed(Path.Combine(dir,"recover.jsonl"),false,"Generic",new string('b',32)))
        {
            var voice=feed.CreateDiscoveredVoice("recover","Recover");
            // First Start accepted, then fresh Update accepted while still
            // inside the producer's 80ms explicit-Start refresh interval.
            // Make just the first record stale deterministically, without
            // sleeping near scheduling cutoffs or changing live TTL policy.
            lock(Gate(feed)){
                Check(voice.Update(.2,1,0,Spectrum()),"queued Start missing");
                Check(voice.Update(.3,1,0,Spectrum()),"queued Update missing");
                var q=(System.Collections.IEnumerable)typeof(LegacyEffectFeed).GetField("queue",BindingFlags.Instance|BindingFlags.NonPublic).GetValue(feed);
                var first=q.Cast<object>().First();var stamp=first.GetType().GetField("Stamp");stamp.SetValue(first,(long)-1000);
                feed.RuntimeHealth(true);voice.Stop();
            }
            Settled(feed);var rows=File.ReadAllLines(Path.Combine(dir,"recover.jsonl"));
            var data=rows.Where(x=>x.Contains("\"Phase\":" )).ToArray();
            Check(data.Length==2&&data[0].Contains("\"Phase\":\"Start\"")&&data[0].Contains("\"Level\":0.3")&&data[1].Contains("\"Phase\":\"Stop\""),"fresh original Update not recovered as same-instance Start/Stop");
            Check(feed.RecoveredStarts==1&&feed.GetDropCount(ProducerDropReason.WriterAge,ProducerDropKind.Start)==1,"recovery diagnostics wrong");
            Check(rows.Any(x=>x.Contains("HapticBridgeRuntimeHealth")),"fresh positive measurement failed runtime health");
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
            Check(feed.AttemptedRecords==130&&feed.AcceptedRecords==129&&feed.GetAttemptedRecordCount(ProducerDropKind.Stop)==65&&feed.GetAcceptedRecordCount(ProducerDropKind.Stop)==64&&feed.WrongPublisherCalls==0,"ordinary terminal mailbox admission counts");
        }
        Console.WriteLine("PASS reason-specific producer loss diagnostics and distinct attempted/admitted counts");return 0;
    }
}
