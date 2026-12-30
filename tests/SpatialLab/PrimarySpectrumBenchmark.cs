using System.Diagnostics;
using System.Text.Json;
using HapticBridge.Core.Spatial;

internal static class PrimarySpectrumBenchmark
{
    public static void Run(string report)
    {
        var results=new List<object>();
        foreach(int count in new[]{1,6,32})foreach(bool spectrum in new[]{false,true})
        {
            var p=SpatialProfile.Universal;
            // Deliberately more independent event routes than the usual
            // game default to stress all spectral oscillators. 32 voices
            // across 16 routes is a bounded worst-case input, not a typical game.
            int routeCount=Math.Min(count,16);
            p=p with {Graph=new ProgramGraph(Enumerable.Range(0,routeCount).Select(i=>new Route(SourceBand.Event,Sound.Impact,0,
                Minimum:.5,AttackMs:1,ReleaseMs:22,EventId:"fixture."+i,Threshold:.001)).ToArray(),StereoFallback:false,HighDetail:true,FineSteering:true)};
            var engine=new SpatialEngine(p);short[] zero=new short[480],output=new short[480];var events=new Emitter[count];
            double[] power=Enumerable.Repeat(1d/EventSpectrum.Count,EventSpectrum.Count).ToArray();
            for(int i=0;i<events.Length;i++)events[i]=new("fixture."+(i%routeCount),i+1,Phase.Start,0,Sound.Impact,i%2==0?-.8:.8,1,.015,"fixture",Spectrum:spectrum?power:null);
            void Render(int block){for(int i=0;i<events.Length;i++)events[i]=events[i] with {Phase=block==0?Phase.Start:Phase.Update,Milliseconds=block*5};engine.Render(zero,output,events,block*5);}
            const int warmup=2000;for(int i=0;i<warmup;i++)Render(i);
            const int runs=3000;long[] ticks=new long[runs];int peak=0;
            long startAlloc=GC.GetAllocatedBytesForCurrentThread();
            for(int i=0;i<runs;i++)
            {long t=Stopwatch.GetTimestamp();Render(i+warmup);ticks[i]=Stopwatch.GetTimestamp()-t;foreach(short v in output)peak=Math.Max(peak,Math.Abs((int)v));}
            long alloc=GC.GetAllocatedBytesForCurrentThread()-startAlloc;
            long steadyStart=GC.GetAllocatedBytesForCurrentThread();
            for(int i=0;i<runs;i++)Render(i+warmup+runs);
            long steadyAllocated=GC.GetAllocatedBytesForCurrentThread()-steadyStart;
            Array.Sort(ticks);double us(long v)=>v*1e6/Stopwatch.Frequency;
            var row=new {Emitters=count,Routes=routeCount,Spectrum=spectrum,Blocks=runs,MedianUs=us(ticks[runs/2]),P95Us=us(ticks[(int)(runs*.95)]),P99Us=us(ticks[(int)(runs*.99)]),WorstUs=us(ticks[^1]),AllocatedBytes=alloc,SteadyRenderAllocatedBytes=steadyAllocated,Peak=peak};
            results.Add(row);Console.WriteLine(JsonSerializer.Serialize(row));
            if(peak>16000*p.Strength||steadyAllocated!=0)throw new InvalidDataException("Unbounded primary render output/allocation");
        }
        File.WriteAllText(report,JsonSerializer.Serialize(results,new JsonSerializerOptions{WriteIndented=true}));
    }
}
