using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using HapticBridge.AuthorizedLegacy;

internal static class SinglePublisherTests
{
    const BindingFlags Members=BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic;
    static readonly Type RingType=typeof(LegacyEffectFeed).GetNestedType("SinglePublisher",BindingFlags.NonPublic);
    static readonly Type RecordType=typeof(LegacyEffectFeed).GetNestedType("Record",BindingFlags.NonPublic);
    static void Check(bool condition,string why){if(!condition)throw new Exception(why);}
    static object Ring(){return Activator.CreateInstance(RingType,true);}
    static object Record(int n){var r=Activator.CreateInstance(RecordType,true);RecordType.GetField("Instance",Members).SetValue(r,(long)n);return r;}
    static object Call(object ring,string name,params object[] args){return RingType.GetMethod(name,Members).Invoke(ring,args);}
    static bool Flag(object ring,string name){return (bool)RingType.GetProperty(name,Members).GetValue(ring);}
    static bool Push(object ring,object r,bool terminal,out ProducerDropReason reason,out int occupancy,out bool overflow)
    {
        object[] args={r,terminal,ProducerDropReason.QueueCapacity,0,false};
        bool ok=(bool)Call(ring,"Publish",args);
        reason=(ProducerDropReason)args[2];occupancy=(int)args[3];overflow=(bool)args[4];
        return ok;
    }
    static int Drain(object ring,Array batch){return (int)Call(ring,"Drain",batch);}
    static bool Admit(object ring,object r,bool terminal)
    {
        Check((bool)Call(ring,"Begin"),"unexpected admission fence rejection");
        try{return Push(ring,r,terminal,out _,out _,out _);}
        finally{Call(ring,"End");}
    }
    static void CapacityAndClose()
    {
        object ring=Ring();
        try
        {
            for(int i=0;i<192;i++)
            {
                Check((bool)Call(ring,"Begin"),"ring admission unexpectedly rejected");
                try
                {
                    Check(Push(ring,Record(i),i>=96,out _,out int occupancy,out bool overflow),"ring rejected below exact bound");
                    Check(overflow==(i>=128)&&occupancy==(i>=128?i-127:i+1),"logical count mismatch");
                    if(i==95)Check(!Push(ring,Record(999),false,out ProducerDropReason reason,out _,out _)&&reason==ProducerDropReason.QueueCapacity,"ordinary rejection mismatch");
                    if(i==191)Check(!Push(ring,Record(999),true,out ProducerDropReason reason,out _,out _)&&reason==ProducerDropReason.TerminalMailboxCapacity,"overflow rejection mismatch");
                }
                finally{Call(ring,"End");}
            }
            var batch=Array.CreateInstance(RecordType,16);
            int expected=0,count;
            while((count=Drain(ring,batch))!=0)
                for(int n=0;n<count;n++)Check((long)RecordType.GetField("Instance",Members).GetValue(batch.GetValue(n))==expected++,"tagged FIFO ordering");
            Check(expected==192,"lost accepted ring slots");
            // Force writer close/empty check before an already admitted
            // producer publishes. It may neither settle nor permit a second
            // admission until the in-progress producer has settled.
            Check((bool)Call(ring,"Begin"),"initial close barrier admission");
            Call(ring,"Close");
            Check(!Flag(ring,"Settled")&&!Flag(ring,"ProducerSettled")&&!(bool)Call(ring,"Begin"),"premature close settlement");
            Check(Push(ring,Record(192),true,out _,out _,out _),"admitted record lost to close");
            Call(ring,"Signal");Call(ring,"End");
            Check(!Flag(ring,"Settled")&&Flag(ring,"ProducerSettled"),"close forgot queued record");
            Check(Drain(ring,batch)==1&&(long)RecordType.GetField("Instance",Members).GetValue(batch.GetValue(0))==192,"last publication lost");
            Check(Flag(ring,"Settled")&&!(bool)Call(ring,"Begin"),"close fence did not settle");
        }
        finally{((IDisposable)ring).Dispose();}
    }
    static void ConcurrentWrap()
    {
        object ring=Ring();const int n=20000;
        var accepted=new List<object>();var consumed=new List<object>();Exception readerFailure=null;
        var done=new ManualResetEvent(false);
        var reader=new Thread(()=>{
            try{
                var batch=Array.CreateInstance(RecordType,16);
                while(!Flag(ring,"Settled")){
                    int count=Drain(ring,batch);
                    for(int i=0;i<count;i++)consumed.Add(batch.GetValue(i));
                    if(count==0)Thread.Yield();
                }
            }catch(Exception e){readerFailure=e;}finally{done.Set();}
        });
        try
        {
            reader.Start();
            for(int i=0;i<n;i++)
            {
                var record=Record(i);
                // This tests *all* accepted items under varying release
                // timing, wraparound and many close/restarts of admission.
                // The fixture alone may retry: production never retries.
                while(!Admit(ring,record,i%3==0))Thread.Yield();
                accepted.Add(record);
            }
            Call(ring,"Close");
            Check(done.WaitOne(5000)&&readerFailure==null,"reader did not settle");
            Check(accepted.SequenceEqual(consumed),"reader reordered, lost or duplicated accepted slots");
        }
        finally{Call(ring,"Close");reader.Join(5000);done.Close();((IDisposable)ring).Dispose();}
    }
    static void ActualWire(string dir)
    {
        string path=Path.Combine(dir,"spsc-wire.jsonl");
        using(var feed=new LegacyEffectFeed(path,false,singlePublisherThreadId:Thread.CurrentThread.ManagedThreadId))
        {
            var voice=feed.CreateDiscoveredVoice("spsc.voice","Measured");
            var spectrum=new double[14];spectrum[5]=1;
            bool offthreadAccepted=true;
            var gate=typeof(LegacyEffectFeed).GetField("gate",Members).GetValue(feed);
            var gateHeld=new ManualResetEvent(false);var release=new ManualResetEvent(false);
            var blocker=new Thread(()=>{lock(gate){gateHeld.Set();release.WaitOne();}});
            blocker.Start();
            try
            {
                Check(gateHeld.WaitOne(500),"old gate not held");
                Check(voice.Update(.2,1,0,spectrum),"single publisher blocked or dropped under legacy gate");
                var wrong=new Thread(()=>{offthreadAccepted=voice.Update(.9,1,0,spectrum);voice.Stop();feed.Pulse(true);feed.RuntimeHealth(true);});
                wrong.Start();Check(wrong.Join(500)&&!offthreadAccepted,"wrong-thread call accepted or blocked");
                voice.Stop();
                Check(voice.Update(.3,1,0,spectrum),"restart rejected");voice.Stop();
            }
            finally{release.Set();blocker.Join();gateHeld.Close();release.Close();}
            feed.Dispose();
            Check(feed.DropDiagnosticsFinal&&!feed.Failed&&feed.Dropped==0,"failed single publisher settle");
            Check(!voice.Update(.7,1,0,spectrum),"publication after disposal accepted");
        }
        var rows=File.ReadAllLines(path).Where(x=>x.Contains("\"Phase\"")).ToArray();
        Check(rows.Length==4&&rows[0].Contains("\"Instance\":1,\"Phase\":\"Start\"")&&rows[1].Contains("\"Instance\":1,\"Phase\":\"Stop\"")&&
            rows[2].Contains("\"Instance\":2,\"Phase\":\"Start\"")&&rows[3].Contains("\"Instance\":2,\"Phase\":\"Stop\""),"wire lifecycle duplicate/orphan/restart");
        Check(!rows.Any(x=>x.Contains("\"Level\":0.9")),"wrong-thread measurement reached wire");
    }
    internal static int Run(string dir)
    {
        Directory.CreateDirectory(dir);CapacityAndClose();ConcurrentWrap();ActualWire(dir);
        Console.WriteLine("PASS opt-in SPSC exact tagged capacity/order, deterministic close fence, 20000 concurrent wraps, old gate isolation and wrong-thread wire lifecycle");return 0;
    }
}
