using System.Text.Json;
using HapticBridge.Core.Spatial;

internal static class FeedGenerationEvidenceTests
{
    private static void Check(bool value,string message)
    {if(!value)throw new InvalidOperationException("Feed-generation evidence: "+message);}
    private static async Task Until(Func<bool> value,string message)
    {for(int i=0;i<200;i++){if(value())return;await Task.Delay(5);}Check(false,message);}
    private static string Packet(long sequence,Phase phase=Phase.Start,double level=.1,double[]? spectrum=null,EventAdapter adapter=EventAdapter.Generic)
        =>JsonSerializer.Serialize(new EventPacket(spectrum==null?1:2,adapter,sequence,"opaque.identity",1,phase,
            Sound.Impact,level,1,0,Spectrum:spectrum),SpatialProfile.Options);
    private static void Append(string path,params string[] lines)=>File.AppendAllText(path,string.Join("\n",lines)+"\n");
    private static async Task Stop(Task follow,CancellationTokenSource stop)
    {stop.Cancel();try{await follow;}catch(OperationCanceledException){}}
    public static async Task Run()
    {
        var root=Directory.CreateTempSubdirectory("hb-feed-evidence-");
        try
        {
            string path=Path.Combine(root.FullName,"fresh.jsonl");
            var feed=new AuthorizedEventFeed(EventAdapter.Generic,EngineFeedPolicy.ObserveOnly);
            using var stop=new CancellationTokenSource();var follow=feed.FollowNew(path,stop.Token);
            try
            {
                double[] power=new double[14];power[4]=1;
                Append(path,"{\"HapticBridgeEpoch\":1}",Packet(1,Phase.Stop,0),
                    "{\"HapticBridgeEffectsAlive\":1}");
                await Until(()=>feed.Counts.Received==1&&feed.Counts.Rejected==1,"terminal/legacy marker read");
                Check(feed.HasReceivedInGeneration&&feed.Evidence is {Connected:true,MetadataRecords:0,PositiveSpectrumRecords:0},
                    "opened feed and lone Stop cannot establish live source evidence");
                Append(path,Packet(2),Packet(3,Phase.Update,0,power),Packet(4,spectrum:new double[14]),
                    Packet(4,spectrum:power,adapter:EventAdapter.OpenAL));
                await Until(()=>feed.Evidence.MetadataRecords==2&&feed.Counts.Rejected==3,"metadata and invalid packets read");
                Check(feed.Evidence is {MetadataRecords:2,PositiveSpectrumRecords:0,LastSpectrumReceipt:long.MinValue},
                    "metadata and zero-level spectrum distinct from positive spectral activity");
                Append(path,Packet(4,spectrum:power));
                await Until(()=>feed.Evidence.PositiveSpectrumRecords==1,"positive spectrum read");
                var initial=feed.Evidence;
                Check(initial.MetadataRecords==3&&initial.LastMetadataReceipt==initial.LastSpectrumReceipt&&
                    initial.LastSpectrumReceipt<=Environment.TickCount64&&!feed.EffectsAlive(Environment.TickCount64),
                    "valid read-only claimed evidence does not widen observation-only ownership");

                // A replacement generation has only one terminal event: the
                // previous positive measurement is not current evidence.
                string replacement=path+".new";
                Append(replacement,"{\"HapticBridgeEpoch\":2}",Packet(1,Phase.Stop,0));
                File.Move(replacement,path,true);
                await Until(()=>feed.Evidence.Generation>initial.Generation&&feed.HasReceivedInGeneration,"replacement read");
                Check(feed.Evidence is {Connected:true,MetadataRecords:0,PositiveSpectrumRecords:0,
                    LastMetadataReceipt:long.MinValue,LastSpectrumReceipt:long.MinValue},"no carryover across file generation");
                Append(path,Packet(2,spectrum:power));
                await Until(()=>feed.Evidence.PositiveSpectrumRecords==1,"new-generation spectrum");
                long generation=feed.Evidence.Generation;
                using(var burst=new FileStream(path,FileMode.Append,FileAccess.Write,FileShare.ReadWrite))
                {burst.Write(System.Text.Encoding.UTF8.GetBytes(new string('x',1_048_576)+"\n"));burst.Flush();}
                await Until(()=>feed.Evidence.Generation>generation,"backlog reset");
                Check(feed.Evidence is {MetadataRecords:0,PositiveSpectrumRecords:0},"skipped backlog invalidates previous scope evidence");
                Append(path,Packet(1,spectrum:power));
                await Until(()=>feed.Evidence.PositiveSpectrumRecords==1,"positive record after backlog");
                // Force a first backlog skip into a partially written
                // oversize record. The continuation alone exceeds a full
                // backlog threshold. A Start after its newline belongs to
                // the already-published reset generation, not the old burst.
                long splitGeneration=feed.Evidence.Generation;
                File.AppendAllText(path,new string('x',131072));
                await Until(()=>feed.Evidence.Generation>splitGeneration,"partial backlog reset");
                Check(feed.Evidence is {MetadataRecords:0,PositiveSpectrumRecords:0},"partial backlog invalidates old evidence");
                File.AppendAllText(path,new string('x',131072)+"\n"+Packet(1,spectrum:power)+"\n");
                await Until(()=>feed.Evidence.PositiveSpectrumRecords==1,"positive record after split backlog continuation");
                File.Delete(path);
                await Until(()=>!feed.Evidence.Connected,"deleted feed disconnects");
                Check(feed.Evidence is {MetadataRecords:0,PositiveSpectrumRecords:0},"disconnect masks previous evidence");
            }finally{await Stop(follow,stop);}
            var legacy=new LiveDig();
            using var legacyStop=new CancellationTokenSource();
            string legacyPath=Path.Combine(root.FullName,"legacy.txt");var legacyFollow=legacy.FollowNew(legacyPath,legacyStop.Token);
            try{
                Append(legacyPath,"ACTION[Server]: HB_DIG_V1 -0.75");
                await Until(()=>legacy.HasReceivedInGeneration,"legacy cue parsed");
                Check(legacy.Evidence is {MetadataRecords:0,PositiveSpectrumRecords:0},"legacy game cue not middleware-source wire evidence");
            }finally{await Stop(legacyFollow,legacyStop);}
        }finally{root.Delete(true);}
        Console.WriteLine("PASS feed-generation evidence: metadata vs positive spectrum, terminal/zero/invalid/legacy exclusions, reset and disconnect; no ownership claim");
    }
}
