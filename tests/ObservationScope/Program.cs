using HapticBridge.Core.Spatial;

static void Check(bool ok,string message)
{
    if(!ok)throw new Exception("Observation runtime scope: "+message);
}
string root=Path.Combine(Path.GetTempPath(),"hb-observation-scope-"+Guid.NewGuid().ToString("N"));
Directory.CreateDirectory(root);
try
{
    string exe=Path.Combine(root,"fixture.exe");
    File.WriteAllText(exe,"observation runtime scope fixture");
    var game=Game.Manual(exe);
    string cacheDir=Path.Combine(root,"cache");
    var a=new RuntimeSourceIdentity(EventAdapter.OpenAL,game.Build,"OpenAL Soft 1.25.2","ELF x64",new string('A',64));
    var b=a with {AdapterFingerprint=new string('B',64)};
    var spectrum=new double[14];spectrum[10]=1;
    var effect=new Emitter("scope.fixture",1,Phase.Start,0,Sound.Impact,.5,.9,.2,"AuthorizedFeed.OpenAL",Spectrum:spectrum);
    Feature[] bands=[new(.5,0,.8,0,.4,Sound.Impact),new(.1,0,.8,0,.1,Sound.Impact),
        new(.1,0,.8,0,.1,Sound.Impact),new(.1,0,.8,0,.1,Sound.Impact)];
    short[] pcm=new short[480];
    async Task Capture(RuntimeSourceIdentity? runtime)
    {
        await using var cache=new Observations(cacheDir,game,captureRoute:ObservationRoute.Engine,runtime:runtime);
        cache.Offer(bands,pcm,0,[effect],primaryOnly:true);
    }
    await Capture(a);
    Dictionary<string,string> receiptA;
    string fileA;
    await using(var cache=new Observations(cacheDir,game,runtime:a))
    {
        var samples=cache.Read(out receiptA,ObservationRoute.Engine);
        Check(samples.Count==1,"runtime A snapshot missing");fileA=samples.Keys.Single();
    }
    await using(var cache=new Observations(cacheDir,game,runtime:b))
    {
        Check(cache.Read(out _,ObservationRoute.Engine).Count==0,"runtime B saw runtime A snapshot");
        cache.ClearProcessed(receiptA);
        Check(File.Exists(fileA),"runtime B removed runtime A snapshot");
    }
    // Same short filename suffix, different full identity: do not expose
    // or overwrite the competing valid snapshot. A collision degrades only
    // new capture availability, not isolation.
    var collision=a with {AdapterFingerprint=new string('A',16)+new string('C',48)};
    await Capture(collision);
    await using(var cache=new Observations(cacheDir,game,runtime:collision))
    {
        Check(cache.Read(out _,ObservationRoute.Engine).Count==0,"short fingerprint collision exposed runtime A");
        cache.ClearProcessed(receiptA);
        Check(File.Exists(fileA),"collision scope removed runtime A");
    }
    await Capture(b);
    await Capture(null); // legacy/developer exporter, same game and same cue
    await using(var cache=new Observations(cacheDir,game,captureRoute:ObservationRoute.MixedStereo))
        cache.Offer(bands,pcm,0);
    string fileB;
    await using(var cache=new Observations(cacheDir,game,runtime:b))
    {
        var samples=cache.Read(out var receiptB,ObservationRoute.Engine);
        Check(samples.Count==1,"runtime B scoped snapshot absent");fileB=samples.Keys.Single();
        Check(fileB!=fileA,"different runtime overwrote prior snapshot");
        cache.ClearProcessed(receiptB);
        Check(!File.Exists(fileB)&&File.Exists(fileA),"receipt deletes wrong scope");
        Check(cache.Read(out _,ObservationRoute.MixedStereo).Count==1,"runtime B mixed route should remain universal");
    }
    await using(var cache=new Observations(cacheDir,game))
    {
        var samples=cache.Read(out var receipts,ObservationRoute.Engine);
        Check(samples.Count==1&&samples.Keys.Single()!=fileA,"legacy/developer exporter visible only to unbound scope");
        cache.ClearProcessed(receiptA);
        Check(File.Exists(fileA),"unbound cache removed runtime snapshot");
        Check(cache.Read(out _,ObservationRoute.MixedStereo).Count==1,"unbound mixed route lost");
    }
    await using(var cache=new Observations(cacheDir,game,runtime:a))
    {
        Check(cache.Read(out _,ObservationRoute.Engine).Keys.Single()==fileA,"runtime A exact snapshot lost");
        cache.ClearProcessed(receiptA);Check(!File.Exists(fileA),"matching exact receipt failed");
    }
    await EngineObservationIsolationTests.Run(Path.Combine(root,"legacy-isolation"));
    Console.WriteLine("PASS same-build runtime snapshot isolation, exact receipt deletion and universal mixed route");
}
finally{Directory.Delete(root,true);}
