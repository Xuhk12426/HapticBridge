using System.Diagnostics;
using System.Text.Json;
using HapticBridge.Core.Spatial;

internal static class ObservationBenchmark
{
    public static async Task Run(string report)
    {
        string directory=Path.Combine(Path.GetTempPath(),"hb-obs-bench-"+Guid.NewGuid().ToString("N"));
        var game=new Game("local-obs-test","Observation benchmark",null,"fixture-v1");
        const int frames=2000,voices=16;
        var samples=new short[480];var bands=new Feature[4];var spectrum=new double[14];spectrum[8]=1;
        var events=new Emitter[voices];var identities=Enumerable.Range(0,voices).Select(v=>"bench."+v).ToArray();var elapsed=new double[frames];
        int drops=0,stored=0,complete=0,downsampled=0,maxFrame=0,historyCount=0;long allocated=0;
        int[] gcBefore=[GC.CollectionCount(0),GC.CollectionCount(1),GC.CollectionCount(2)];var deadlines=new double[frames];
        try
        {
            await using(var cache=new Observations(directory,game))
            {
                // Dedicated audio-like caller, not an async ThreadPool continuation.
                await Task.Factory.StartNew(()=>{
                var timer=Stopwatch.StartNew();
                for(int frame=0;frame<frames;frame++)
                {
                    long now=frame*5;
                    for(int v=0;v<voices;v++)events[v]=new(identities[v],v+1,frame%16==0?Phase.Start:Phase.Update,now,
                        Sound.Impact,v%2==0?-.85:.85,1,.02+.2*Math.Abs(Math.Sin(frame*.05+v)),
                        "AuthorizedFeed.Generic",Spectrum:spectrum);
                    long before=GC.GetAllocatedBytesForCurrentThread(),start=Stopwatch.GetTimestamp();
                    cache.Offer(bands,samples,now,frame%2==0?events:[],primaryOnly:true);
                    elapsed[frame]=Stopwatch.GetElapsedTime(start).TotalMicroseconds;
                    if(elapsed[frame]>elapsed[maxFrame])maxFrame=frame;
                    allocated+=GC.GetAllocatedBytesForCurrentThread()-before;
                    int remaining=(int)((frame+1)*5-timer.ElapsedMilliseconds);
                    deadlines[frame]=Math.Max(0,timer.Elapsed.TotalMilliseconds-(frame+1)*5);
                    if(remaining>0)Thread.Sleep(remaining);
                }
                for(int v=0;v<voices;v++)events[v]=events[v] with {Phase=Phase.Stop,Milliseconds=frames*5,Level=0};
                cache.Offer(bands,samples,frames*5,events,primaryOnly:true);
                drops=cache.Dropped;
                },CancellationToken.None,TaskCreationOptions.LongRunning,TaskScheduler.Default);
            }
            await using(var reader=new Observations(directory,game))
            {
                var histories=reader.ReadHistories(128);stored=Observations.Usage(directory).Count;historyCount=histories.Length;
                complete=histories.Count(h=>h.Complete);downsampled=histories.Count(h=>h.Downsampled);
            }
            var top=elapsed.Select((us,frame)=>new{frame,us,LateMs=deadlines[frame]}).OrderByDescending(x=>x.us).Take(10).ToArray();
            Array.Sort(elapsed);Array.Sort(deadlines);
            double percentile(double q)=>elapsed[(int)((elapsed.Length-1)*q)];
            var result=new {frames,voices,Milliseconds=frames*5,MedianUs=percentile(.5),P95Us=percentile(.95),
                P99Us=percentile(.99),WorstUs=elapsed[^1],WorstFrame=maxFrame,WorstFrames=top,DeadlineP99Ms=deadlines[(int)((frames-1)*.99)],DeadlineMaxMs=deadlines[^1],
                GcCollections=Enumerable.Range(0,3).Select(g=>GC.CollectionCount(g)-gcBefore[g]).ToArray(),AllocatedBytesPerBlock=allocated/(double)frames,
                Drops=drops,StoredRecords=stored,Histories=historyCount,CompleteHistories=complete,DownsampledHistories=downsampled,
                Scope="dedicated paced software observation producer; 16 synthetic source identities; no model, controller or native Windows execution"};
            File.WriteAllText(report,JsonSerializer.Serialize(result,new JsonSerializerOptions{WriteIndented=true}));
            Console.WriteLine(JsonSerializer.Serialize(result));
        }
        finally{if(Directory.Exists(directory))Directory.Delete(directory,true);}
    }
}
