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

    public static async Task RunChurn(string report,int seconds)
    {
        if(seconds is <10 or >180)throw new ArgumentOutOfRangeException(nameof(seconds));
        string directory=Path.Combine(Path.GetTempPath(),"hb-obs-churn-"+Guid.NewGuid().ToString("N"));
        var game=new Game("local-obs-churn","Observation churn benchmark",null,"fixture-v3");
        const int voiceCount=16;
        int frames=seconds*200;
        var samples=new short[480];var bands=new Feature[4];var spectrum=new double[14];spectrum[8]=1;
        var ids=Enumerable.Range(0,voiceCount).Select(v=>"churn."+v).ToArray();
        var periods=Enumerable.Range(0,voiceCount).Select(v=>30+v*9).ToArray();
        var instances=new long[voiceCount];var events=new Emitter[voiceCount*2];
        long nextInstance=0,alloc=0;int started=0,stopped=0;
        double[] elapsed=new double[frames],late=new double[frames];
        var process=Process.GetCurrentProcess();var cpuBefore=process.TotalProcessorTime;
        int[] beforeGc=[GC.CollectionCount(0),GC.CollectionCount(1),GC.CollectionCount(2)];
        try
        {
            var cache=new Observations(directory,game,effectHistoryRetention:64);
            await using(cache)
            {
                await Task.Factory.StartNew(()=>{
                    var timer=Stopwatch.StartNew();
                    Emitter Event(int v,long instance,Phase phase,long time,double level)=>new(ids[v],instance,phase,time,Sound.Impact,v%2==0?-.8:.8,1,level,"AuthorizedFeed.Generic",Spectrum:spectrum);
                    for(int f=0;f<frames;f++)
                    {
                        long now=f*5;int count=0;
                        for(int v=0;v<voiceCount;v++)
                        {
                            // One rare identity only in the first three seconds:
                            // repetitive later effects must not evict it.
                            bool done=v==0&&f>=600;
                            bool cycle=f%periods[v]==0;
                            if(instances[v]!=0&&(done||cycle)){events[count++]=Event(v,instances[v],Phase.Stop,now,0);instances[v]=0;stopped++;}
                            if(done)continue;
                            if(instances[v]==0){instances[v]=++nextInstance;events[count++]=Event(v,instances[v],Phase.Start,now,.003+(v%5)*.04);started++;}
                            else if(f%2==0)events[count++]=Event(v,instances[v],Phase.Update,now,.003+.35*Math.Abs(Math.Sin(f*.13+v)));
                        }
                        long allocatedBefore=GC.GetAllocatedBytesForCurrentThread(),begin=Stopwatch.GetTimestamp();
                        cache.Offer(bands,samples,now,events.AsSpan(0,count),primaryOnly:true);
                        elapsed[f]=Stopwatch.GetElapsedTime(begin).TotalMicroseconds;
                        alloc+=GC.GetAllocatedBytesForCurrentThread()-allocatedBefore;
                        int sleep=(int)((f+1)*5-timer.ElapsedMilliseconds);
                        late[f]=Math.Max(0,timer.Elapsed.TotalMilliseconds-(f+1)*5);
                        if(sleep>0)Thread.Sleep(sleep);
                    }
                    int end=0;
                    for(int v=0;v<voiceCount;v++)if(instances[v]!=0){events[end++]=Event(v,instances[v],Phase.Stop,frames*5,0);stopped++;}
                    cache.Offer(bands,samples,frames*5,events.AsSpan(0,end),primaryOnly:true);
                },CancellationToken.None,TaskCreationOptions.LongRunning,TaskScheduler.Default);
            }
            int drops=cache.Dropped,pruned=cache.PrunedHistories;
            EffectHistory[] histories;await using(var reader=new Observations(directory,game))histories=reader.ReadHistories(128);
            var storage=Observations.Usage(directory);
            var cpu=(process.TotalProcessorTime-cpuBefore).TotalSeconds;process.Refresh();
            Array.Sort(elapsed);Array.Sort(late);
            double Pt(double[] x,double q)=>x[(int)((x.Length-1)*q)];
            var result=new {Seconds=seconds,Frames=frames,Voices=voiceCount,Started=started,Stopped=stopped,
                MedianUs=Pt(elapsed,.5),P95Us=Pt(elapsed,.95),P99Us=Pt(elapsed,.99),WorstUs=elapsed[^1],
                DeadlineP99Ms=Pt(late,.99),DeadlineMaxMs=late[^1],CpuSeconds=cpu,AverageCpuCores=cpu/seconds,
                PeakWorkingSetBytes=process.PeakWorkingSet64,AllocatedBytesPerBlock=alloc/(double)frames,
                GcCollections=Enumerable.Range(0,3).Select(g=>GC.CollectionCount(g)-beforeGc[g]).ToArray(),
                Dropped=drops,IntentionallyPruned=pruned,Stored=histories.Length,Complete=histories.Count(h=>h.Complete),
                DistinctIdentities=histories.Select(h=>h.Id).Distinct().Count(),RareRetained=histories.Any(h=>h.Id=="churn.0"),
                StoredRecords=storage.Count,StorageBytes=storage.Bytes,Scope="paced 5ms controlled isolated source churn; digital software logging, not Windows WASAPI or hardware latency"};
            File.WriteAllText(report,JsonSerializer.Serialize(result,new JsonSerializerOptions{WriteIndented=true}));
            Console.WriteLine(JsonSerializer.Serialize(result));
            if(result.RareRetained==false||result.Stored>64||result.DistinctIdentities<voiceCount||result.Dropped!=0)
                throw new InvalidDataException("Long-run source history coverage or bounded retention failed.");
        }
        finally{if(Directory.Exists(directory))Directory.Delete(directory,true);}
    }
}
