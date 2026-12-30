using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using HapticBridge.Core.Spatial;

internal static class EngineObservationIsolationTests
{
    private static void Check(bool ok,string message)
    {
        if(!ok)throw new Exception("Engine observation isolation: "+message);
    }

    public static async Task Run(string root)
    {
        Directory.CreateDirectory(root);
        string exe=Path.Combine(root,"fixture.exe");
        File.WriteAllText(exe,"isolated observation fixture");
        var game=Game.Manual(exe);
        var spectrum=new double[14];
        spectrum[1]=.25;
        spectrum[10]=.75;
        var effect=new Emitter("effect.source",1,Phase.Start,0,Sound.Impact,.8,.9,.2,"AuthorizedFeed.OpenAL",Spectrum:spectrum);
        Feature[] mixedA=[new(.98,-1,1,1,.99,Sound.Dialogue),new(.01,-.8,.9,-1,.15,Sound.Music),
            new(.83,-.4,.8,-.2,.68,Sound.Ambient),new(.25,.4,.8,0,.24,Sound.Engine)];
        Feature[] mixedB=[new(.01,.2,.3,0,0,Sound.Ambient),new(.05,.9,.7,1,.04,Sound.Impact),
            new(.12,1,.2,-1,.03,Sound.Bright),new(.99,1,.99,.8,.99,Sound.Music)];
        Feature[] expected=[new(.1,.8,.9,0,0,Sound.Impact),new(0,0,0,0,0,Sound.Unknown),
            new(0,0,0,0,0,Sound.Unknown),new(.2*Math.Sqrt(.75),.8,.9,0,0,Sound.Impact)];
        async Task<Sample> Capture(string dir,Feature[] mixed,short pcm)
        {
            await using(var cache=new Observations(dir,game,captureRoute:ObservationRoute.Engine))
                cache.Offer(mixed,Enumerable.Repeat(pcm,480).ToArray(),0,[effect],primaryOnly:true);
            var file=Directory.EnumerateFiles(dir,"*.hbobs").Single();
            var disk=JsonSerializer.Deserialize<Sample>(File.ReadAllBytes(file))!;
            Check(disk.Bands.SequenceEqual(expected)&&disk.Pcm.All(x=>x==0),"new engine file leaked mixed bands or PCM");
            await using var reader=new Observations(dir,game);
            var read=reader.Read(out var receipts,ObservationRoute.Engine);
            Check(read.Count==1&&read.Values.Single().Bands.SequenceEqual(expected)&&read.Values.Single().Pcm.All(x=>x==0),
                "new engine read disagrees with isolated source");
            Check(receipts[Path.GetFileName(file)]==Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(file))),"new receipt not the exact on-disk bytes");
            return disk;
        }
        var a=await Capture(Path.Combine(root,"first"),mixedA,32767);
        var b=await Capture(Path.Combine(root,"second"),mixedB,-32768);
        Check(a.Key==b.Key&&a.Bands.SequenceEqual(b.Bands),"same measured effect depends on different stereo noise");
        string neutral=Path.Combine(root,"neutral");
        await using(var cache=new Observations(neutral,game,captureRoute:ObservationRoute.Engine))
            cache.Offer(mixedB,Enumerable.Repeat((short)25000,480).ToArray(),0,[effect with{Spectrum=null}],primaryOnly:true);
        var neutralDisk=JsonSerializer.Deserialize<Sample>(File.ReadAllBytes(Directory.EnumerateFiles(neutral,"*.hbobs").Single()))!;
        Check(neutralDisk.Bands.All(x=>x==new Feature(0,0,0,0,0,Sound.Unknown)),"unmeasured event fabricated coarse spectrum");
        string historical=Path.Combine(root,"historical");
        Directory.CreateDirectory(historical);
        // Reproduce the actual old mixed-input key without relying on the
        // corrected implementation. Include a polluted PCM record as an
        // adversarial case: both raw and derived mixed data must be withheld.
        int dominant=Signature.Strongest(mixedA);
        string key=Signature.Code(dominant,mixedA[dominant]).ToString(System.Globalization.CultureInfo.InvariantCulture)
            +"-"+(int)effect.Category+"-"+(int)((effect.Pan!.Value+1)*4)+"-"
            +Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(effect.Provenance+"|"+effect.Id)))[..16]+"-10-3";
        string prefix=Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(game.Id+"|"+game.Build)))+"-";
        var original=new Sample(key,mixedA,Enumerable.Repeat((short)12000,480).ToArray(),effect,Guid.NewGuid());
        string oldPath=Path.Combine(historical,prefix+key+".hbobs");
        var oldBytes=JsonSerializer.SerializeToUtf8Bytes(original);
        File.WriteAllBytes(oldPath,oldBytes);
        await using(var reader=new Observations(historical,game))
        {
            var read=reader.Read(out var receipts,ObservationRoute.Engine);
            var sanitized=read[oldPath];
            Check(sanitized.Bands.SequenceEqual(expected)&&sanitized.Pcm.All(x=>x==0),"historical mixed data exposed");
            Check(sanitized.Key==key&&sanitized.CaptureId==original.CaptureId&&File.ReadAllBytes(oldPath).SequenceEqual(oldBytes),"original key, CaptureId, filename or bytes changed in read migration");
            Check(receipts.Count==1&&receipts[Path.GetFileName(oldPath)]==Convert.ToHexString(SHA256.HashData(oldBytes)),"historical receipt hashes sanitized rather than original data");
            // A concurrent replacement at that same quantized filename must
            // survive cleanup with the old receipt; a newly read receipt
            // may then remove exactly that replacement.
            var replacement=original with {CaptureId=Guid.NewGuid()};
            File.WriteAllBytes(oldPath,JsonSerializer.SerializeToUtf8Bytes(replacement));
            reader.ClearProcessed(receipts);
            Check(File.Exists(oldPath),"old receipt removed new capture");
            read=reader.Read(out var fresh,ObservationRoute.Engine);
            Check(read[oldPath].CaptureId==replacement.CaptureId,"replacement capture unavailable");
            reader.ClearProcessed(fresh);
            Check(!File.Exists(oldPath),"exact replacement receipt failed cleanup");
        }
        Console.WriteLine("PASS engine snapshots independent of mixed input; historical polluted evidence sanitized, exact receipts preserved");
    }
}
