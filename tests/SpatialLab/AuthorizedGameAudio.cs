using System.Text.Json;
using System.Security.Cryptography;
using System.Runtime.InteropServices;
using HapticBridge.Core.Spatial;

internal static class AuthorizedGameAudio
{
    // Actual recorded developer-authorized game mixer output, no synthetic
    // input. This is offline replay, not a Windows capture/hardware test.
    public static void Run(string wave, string report)
    {
        short[] source=DiagnosticLab.Wave(wave), output=new short[480], coarseOut=new short[480];
        string inputHash=Convert.ToHexStringLower(SHA256.HashData(MemoryMarshal.AsBytes(source.AsSpan())));
        var p=SpatialProfile.Universal.WithAuthorizedEventDefaults();
        var v2=new SpatialEngine(p);
        var coarse=new SpatialEngine(p with {Graph=p.Graph! with {FineSteering=false,HighDetail=false}});
        long nonzero=0, coarseNonzero=0, different=0;double rms=0,coarseRms=0,delta=0;
        double[] squared=new double[SpatialEngine.FineFrequencies.Length];int blocks=source.Length/480;
        for(int i=0;i<blocks;i++)
        {
            var block=source.AsSpan(i*480,480);
            // No metadata: actual deterministic fallback path.
            v2.Render(block,output,[],i*5);coarse.Render(block,coarseOut,[],i*5);
            if(output.Any(v=>v!=0))nonzero++;if(coarseOut.Any(v=>v!=0))coarseNonzero++;
            if(!output.AsSpan().SequenceEqual(coarseOut))different++;
            for(int b=0;b<squared.Length;b++)squared[b]+=v2.FineFeatures[b].Energy*v2.FineFeatures[b].Energy;
            for(int j=0;j<480;j++){double a=output[j],b=coarseOut[j];rms+=a*a;coarseRms+=b*b;delta+=(a-b)*(a-b);}
        }
        bool preserved=Convert.ToHexStringLower(SHA256.HashData(MemoryMarshal.AsBytes(source.AsSpan())))==inputHash;
        var result=new {ClipSeconds=source.Length/96000d,Blocks=blocks,NonzeroV2=nonzero,NonzeroCoarse=coarseNonzero,ChangedBlocks=different,
            V2Rms=Math.Sqrt(rms/(blocks*480d)),CoarseRms=Math.Sqrt(coarseRms/(blocks*480d)),RelativeOutputDelta=Math.Sqrt(delta/Math.Max(1,rms)),
            FineCenters=SpatialEngine.FineFrequencies.ToArray(),FineBandRms=squared.Select(x=>Math.Sqrt(x/blocks)).ToArray(),InputUnchanged=preserved,InputHash=inputHash};
        File.WriteAllText(report,JsonSerializer.Serialize(result,new JsonSerializerOptions{WriteIndented=true}));
        Console.WriteLine($"Actual game WAV: {blocks} blocks, {nonzero} V2 nonzero, {different} different from coarse, input unchanged={preserved}");
        if(!preserved||nonzero==0||different==0)throw new InvalidDataException("Game audio fallback replay did not exercise actual renderer");
    }
}
