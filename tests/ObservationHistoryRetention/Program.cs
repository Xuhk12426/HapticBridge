using System.Diagnostics;
using System.Text;
using System.Security.Cryptography;
using HapticBridge.Core.Spatial;

static void Check(bool ok,string message){if(!ok)throw new Exception(message);}
string root=Directory.CreateTempSubdirectory("hb-history-retention-").FullName;
try
{
    var game=new Game("history-fixture","history fixture",null,"fixture-build"){Folder=root};
    Feature[] empty=[new(0,0,0,0,0,Sound.Unknown),new(0,0,0,0,0,Sound.Unknown),new(0,0,0,0,0,Sound.Unknown),new(0,0,0,0,0,Sound.Unknown)];
    var zero=new short[480];var spectrum=new double[14];spectrum[7]=1;
    async Task Capture(string directory,RuntimeSourceIdentity? runtime,int retention,IEnumerable<(string Id,int Instance,string? Context,double Level)> input)
    {
        // Small completed batches drain the real asynchronous writer, avoiding
        // confusion between queue pressure and history retention.
        foreach(var batch in input.Chunk(8))
        {
            await using var observations=new Observations(directory,game,effectHistoryRetention:retention,captureRoute:ObservationRoute.Engine,runtime:runtime);
            long t=100;
            foreach(var item in batch)
            {
                var e=new Emitter(item.Id,item.Instance,Phase.Start,t,Sound.Unknown,null,.2,item.Level,
                    "AuthorizedFeed.Generic",Spectrum:spectrum,Discovery:new(null,null,item.Context,false));
                observations.Offer(empty,zero,t,[e],primaryOnly:true);
                observations.Offer(empty,zero,t+20,[e with {Phase=Phase.Update,Milliseconds=t+20}],primaryOnly:true);
                observations.Offer(empty,zero,t+40,[e with {Phase=Phase.Stop,Milliseconds=t+40,Level=0}],primaryOnly:true);
                t+=100;
            }
        }
    }
    string flood=Path.Combine(root,"flood");
    var early=new List<(string Id,int Instance,string? Context,double Level)>();
    for(int i=0;i<3;i++)
    {
        early.Add(($"recurring.{i}",i*10+1,"mechanical object",.2));
        early.Add(($"recurring.{i}",i*10+2,"mechanical object",.004+i*.001));
        early.Add(($"recurring.{i}",i*10+3,"mechanical object",.08));
    }
    early.Add(("opaque.singleton",100,null,.003));early.Add(("other.singleton",101,"surface context",.007));
    await Capture(flood,null,16,early);
    await Capture(flood,null,16,Enumerable.Range(0,80).Select(i=>($"unique.{i:000}",1000+i,(string?)"same advisory object",.12)));
    await using(var cache=new Observations(flood,game,effectHistoryRetention:16,captureRoute:ObservationRoute.Engine))
    {
        var h=cache.ReadHistories(128);
        Check(h.Length==16,"strict per-scope retention cap");
        for(int i=0;i<3;i++)
        {
            var source=h.Where(x=>x.Id==$"recurring.{i}").ToArray();
            Check(source.Length>=2&&source.Select(x=>(x.SessionId,x.Instance,x.Generation)).Distinct().Count()>=2,
                "recurrent measured source and independent second instance survive later identity flood");
            Check(source.Any(x=>x.Points.Max(p=>p.Level)<=.007),"quiet recurrent exemplar survives later stronger churn");
        }
        Check(h.Any(x=>x.Id=="opaque.singleton"&&x.Points.Max(p=>p.Level)<=.004)&&h.Any(x=>x.Id=="other.singleton"),
            "quiet opaque and distinct-context singleton remain eligible across later flood");
        Check(h.Count(x=>x.Id.StartsWith("unique.",StringComparison.Ordinal))>0,"singleton fragment-like identities not blacklisted");
    }
    Console.WriteLine("PASS actual observation cache retains recurrent, quiet and opaque singleton lifecycle evidence through later 80-ID flood");

    string scoped=Path.Combine(root,"scoped");
    var a=new RuntimeSourceIdentity(EventAdapter.Generic,game.Build,"Unity AudioSource","ELF x64",new string('A',64),"Unity Mono 2019.4.40f1");
    var b=a with {AdapterFingerprint=new string('B',64)};
    await Capture(scoped,b,4,[("b.older.first",1,"old scope",.03),("b.older.second",2,"old scope",.04)]);
    static void LegacyNames(string directory,string fp)
    {
        foreach(string file in Directory.GetFiles(directory,"*.hbeffect").Where(f=>Path.GetFileName(f).Contains("-F"+fp[..16]+"-",StringComparison.Ordinal)).ToArray())
            File.Move(file,file.Replace("-F"+fp[..16]+"-","-",StringComparison.Ordinal));
    }
    LegacyNames(scoped,b.AdapterFingerprint);
    await Capture(scoped,a,128,Enumerable.Range(0,128).Select(i=>($"a.source.{i:000}",2000+i,(string?)"newer foreign identity",.1)));
    LegacyNames(scoped,a.AdapterFingerprint);
    var foreignFiles=Directory.GetFiles(scoped,"*.hbeffect").Where(path=>File.ReadAllText(path).Contains(a.AdapterFingerprint,StringComparison.Ordinal)).ToArray();
    Check(foreignFiles.Length==128,"128 actual runtime A scope histories produced");
    var foreignHashes=foreignFiles.ToDictionary(path=>path,path=>Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(path))),StringComparer.Ordinal);
    foreach(var path in foreignFiles)File.SetLastWriteTimeUtc(path,DateTime.UtcNow.AddSeconds(3));
    await using(var cache=new Observations(scoped,game,effectHistoryRetention:4,captureRoute:ObservationRoute.Engine,runtime:b))
    {
        var scan=Stopwatch.StartNew();var h=cache.ReadHistories(128);scan.Stop();
        Check(h.Length==2&&h.All(x=>x.RuntimeAdapterFingerprint==b.AdapterFingerprint)&&h.All(x=>x.Id.StartsWith("b.",StringComparison.Ordinal)),
            "newer 128 legacy foreign histories cannot starve older exact runtime scope");
        Check(scan.Elapsed<TimeSpan.FromSeconds(5),"128 newer legacy foreign records scan bounded in this fixture");
        Console.WriteLine($"legacy foreign scan: 128 foreign + 2 matching, {scan.Elapsed.TotalMilliseconds:F2} ms");
    }
    await Capture(scoped,b,4,Enumerable.Range(0,10).Select(i=>($"b.new.{i:00}",3000+i,(string?)"fresh scope",.02)));
    await using(var cache=new Observations(scoped,game,effectHistoryRetention:4,captureRoute:ObservationRoute.Engine,runtime:b))
    {
        var h=cache.ReadHistories(128);
        Check(h.Length==4&&h.All(x=>x.RuntimeAdapterFingerprint==b.AdapterFingerprint),"B scope prunes only own validated histories");
    }
    Check(foreignHashes.All(pair=>File.Exists(pair.Key)&&Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(pair.Key)))==pair.Value),
        "other adapter's 128 legacy histories preserved byte-identically through own scope pruning");
    await using(var cache=new Observations(scoped,game,effectHistoryRetention:128,captureRoute:ObservationRoute.Engine,runtime:a))
        Check(cache.ReadHistories(128).Length==128,"runtime A retains independent usable history");
    Check(Directory.GetFiles(scoped,"*.hbeffect").Any(path=>Path.GetFileName(path).Contains("-F"+b.AdapterFingerprint[..16]+"-",StringComparison.Ordinal)),
        "new runtime histories carry short filename namespace and full payload fingerprint");
    var collision=a with {AdapterFingerprint=new string('A',16)+new string('C',48)};
    await Capture(scoped,collision,2,[("collision.scope",4000,"other full fingerprint",.06)]);
    var collisionFile=Directory.GetFiles(scoped,"*.hbeffect").Single(path=>File.ReadAllText(path).Contains(collision.AdapterFingerprint,StringComparison.Ordinal));
    string collisionDigest=Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(collisionFile)));
    await Capture(scoped,a,128,[("a.extra",5000,"current adapter",.08)]);
    await using(var cache=new Observations(scoped,game,effectHistoryRetention:128,captureRoute:ObservationRoute.Engine,runtime:a))
        Check(cache.ReadHistories(128).All(h=>h.RuntimeAdapterFingerprint==a.AdapterFingerprint),"matching short prefix never imports another full adapter fingerprint");
    await using(var cache=new Observations(scoped,game,effectHistoryRetention:2,captureRoute:ObservationRoute.Engine,runtime:collision))
        Check(cache.ReadHistories(128).Single().Id=="collision.scope","colliding full adapter identity reads its own history");
    Check(File.Exists(collisionFile)&&Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(collisionFile)))==collisionDigest,
        "another runtime's pruning cannot delete short-prefix collision");
    var managedBefore=Observations.Usage(scoped);
    var quota=new Observations(scoped,game,bytes:1,effectHistoryRetention:2,captureRoute:ObservationRoute.Engine,runtime:b);
    var blocked=new Emitter("quota.blocked",7777,Phase.Start,10,Sound.Unknown,null,.2,.1,
        "AuthorizedFeed.Generic",Spectrum:spectrum,Discovery:new(null,null,"fresh",false));
    quota.Offer(empty,zero,10,[blocked],primaryOnly:true);
    quota.Offer(empty,zero,30,[blocked with {Phase=Phase.Update,Milliseconds=30}],primaryOnly:true);
    quota.Offer(empty,zero,50,[blocked with {Phase=Phase.Stop,Milliseconds=50,Level=0}],primaryOnly:true);
    await quota.DisposeAsync();
    Check(quota.QuotaDropped>0&&Observations.Usage(scoped)==managedBefore,
        "shared quota denial is explicit and cannot delete unrelated or foreign histories");
    // Hold exact cooperating cache mutex while offering 96 lifecycles. The
    // callback must finish despite disk contention; bounded queues report drops.
    var pressure=new Observations(scoped,game,effectHistoryRetention:4,captureRoute:ObservationRoute.Engine,runtime:b);
    using var acquired=new ManualResetEventSlim(false);using var release=new ManualResetEventSlim(false);
    string cachePath=Path.GetFullPath(scoped);
    if(OperatingSystem.IsWindows())cachePath=cachePath.ToUpperInvariant();
    string mutexName="HapticBridge.ObservationCache."+Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(cachePath)));
    var holder=new Thread(()=>{
        using var mutex=new Mutex(false,mutexName);mutex.WaitOne();
        try{acquired.Set();release.Wait();}finally{mutex.ReleaseMutex();}
    }){IsBackground=true};
    holder.Start();Check(acquired.Wait(TimeSpan.FromSeconds(2)),"test holds cooperating cache lease");
    var times=new double[96*3];
    var producer=Task.Run(()=>{
        var events=new Emitter[1];int sample=0;
        void Offer(Emitter e,long t){
            events[0]=e;long start=Stopwatch.GetTimestamp();
            pressure.Offer(empty,zero,t,events,primaryOnly:true);
            times[sample++]=Stopwatch.GetElapsedTime(start).TotalMilliseconds;
        }
        for(int i=0;i<96;i++)
        {
            long t=100+i*80;
            var e=new Emitter($"pressure.{i:000}",8000+i,Phase.Start,t,Sound.Unknown,null,.2,.09,
                "AuthorizedFeed.Generic",Spectrum:spectrum,Discovery:new(null,null,"pressure context",false));
            Offer(e,t);Offer(e with {Phase=Phase.Update,Milliseconds=t+20},t+20);
            Offer(e with {Phase=Phase.Stop,Milliseconds=t+40,Level=0},t+40);
        }
    });
    bool finished;
    try{finished=await Task.WhenAny(producer,Task.Delay(1500))==producer;}
    finally{release.Set();holder.Join();}
    await producer;await pressure.DisposeAsync();
    Array.Sort(times);double p95=times[(int)Math.Ceiling(times.Length*.95)-1];
    Check(finished&&p95<5&&pressure.Dropped>0,"renderer callback completes while disk lease held; bounded queues report pressure");
    Console.WriteLine($"held disk lease: {times.Length} callbacks, p95={p95:F4} ms, max={times[^1]:F4} ms, dropped={pressure.Dropped}, quotaDropped={pressure.QuotaDropped}");
    int managed=Observations.Usage(scoped).Count;
    File.WriteAllText(Path.Combine(scoped,"unrelated.txt"),"do not remove");
    Check(managed>=132&&Observations.Usage(scoped,clear:true).Count>=132&&Directory.GetFiles(scoped,"*.hbeffect").Length==0&&File.Exists(Path.Combine(scoped,"unrelated.txt")),
        "explicit global usage/clear includes legacy and namespaced histories but preserves unrelated files");
    Console.WriteLine("PASS exact adapter history isolation: 128 newer legacy foreign records cannot hide or be pruned by another runtime; quota and explicit global cleanup");
}
finally{Directory.Delete(root,true);}
