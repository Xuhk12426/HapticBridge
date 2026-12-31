using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using HapticBridge.Core.Spatial;

internal static class LiquidProfilerResearchTests
{
    private static void Check(bool yes,string why){if(!yes)throw new Exception("Liquid profiler research: "+why);}
    private static string Hash(byte[] b)=>Convert.ToHexString(SHA256.HashData(b));
    private static byte[] Wave()
    {
        using var s=new MemoryStream();using var w=new BinaryWriter(s,Encoding.ASCII,true);
        w.Write("RIFF"u8);w.Write(36+320);w.Write("WAVEfmt "u8);w.Write(16);w.Write((short)1);w.Write((short)1);
        w.Write(16000);w.Write(32000);w.Write((short)2);w.Write((short)16);w.Write("data"u8);w.Write(320);
        for(int i=0;i<160;i++)w.Write((short)(i==4?10000:0));return s.ToArray();
    }
    private sealed class Scripted(params LiquidFinal[] answers):ILiquidResearchTransport
    {
        int index;
        public long PeakBytes=>0;
        public ProfilerWorkerMetrics? LastMetrics=>null;
        public bool Started,Disposed;
        public bool Failure;
        public List<(string prompt,bool wave)> Calls {get;}=[];
        public Task Start(string directory,CancellationToken stop){Started=true;return Task.CompletedTask;}
        public Task<LiquidFinal> Complete(string prompt,byte[]? semanticWave,CancellationToken stop)
        {
            Calls.Add((prompt,semanticWave!=null));if(Failure)throw new IOException("controlled transport loss");
            if(index>=answers.Length)throw new Exception("unexpected model query");
            return Task.FromResult(answers[index++]);
        }
        public ValueTask DisposeAsync(){Disposed=true;return ValueTask.CompletedTask;}
    }
    internal static async Task Run()
    {
        var temp=Directory.CreateTempSubdirectory("hb-liquid-profiler-research-");
        try
        {
            string gameDir=Path.Combine(temp.FullName,"game");Directory.CreateDirectory(gameDir);string exe=Path.Combine(gameDir,"fixture.exe");File.WriteAllText(exe,"nonexecuting controlled fixture");
            var game=Game.Manual(exe);
            var rt=new RuntimeSourceIdentity(EventAdapter.Generic,game.Build,"Unity AudioSource","ELF x64",new string('A',64),"Unity Mono 2022.3.5f1");
            var cap=new Capabilities(true,false,"fixture",false,RuntimeAdapter:rt);
            string id="unity.fixture.contact";var scope=RuntimeContextScope.ForLaunch(game,rt,Guid.NewGuid());
            var relations=new RuntimeRelations(RuntimeLink.DescriptorArgument,"Audio.MaterialAction","RollOver","Surface.Apply","Movement layer","ObjectNode");
            var context=new RuntimeContext(1,scope,id,1,3,relations);
            var power=new double[14];power[5]=1;
            var history=new EffectHistory(5,Guid.NewGuid(),game.Id,game.Build,rt.EngineVersion,rt.RuntimeVersion,id,1,0,Sound.Unknown,
                "AuthorizedFeed.Generic",25,true,[new(0,.1,.2,.9,power,null,null,1),new(25,.35,.2,.9,power,null,null,1)],new(null,null,null,true,id),
                SessionId:scope.Session,RuntimeAdapterFingerprint:rt.AdapterFingerprint,Context:context);
            Check(DiscoveryEvidenceGate.HasCorroboratingContext([history],_=>null),"controlled context must already be certain-eligible independently");
            string cacheName=Hash(Encoding.UTF8.GetBytes(game.Id+"|"+game.Build))+"-F"+rt.AdapterFingerprint[..16]+"-"+history.CaptureId.ToString("N")+".hbeffect";
            string Trial(string name)
            {
                string dir=Path.Combine(temp.FullName,name),cache=Path.Combine(dir,"cache");Directory.CreateDirectory(cache);
                File.WriteAllText(Path.Combine(cache,cacheName),JsonSerializer.Serialize(history));return dir;
            }
            string captureRoot=Path.Combine(temp.FullName,"audio");Directory.CreateDirectory(captureRoot);
            string waveName=Guid.NewGuid().ToString("N")+".wav";byte[] wave=Wave();
            string wavePath=Path.Combine(captureRoot,waveName);File.WriteAllBytes(wavePath,wave);
            if(!OperatingSystem.IsWindows()){File.SetUnixFileMode(captureRoot,UnixFileMode.UserRead|UnixFileMode.UserWrite|UnixFileMode.UserExecute);File.SetUnixFileMode(wavePath,UnixFileMode.UserRead|UnixFileMode.UserWrite);}
            var receipt=new ResearchWave(id,history.Provenance,history.CaptureId,history.SessionId,history.Instance,history.Generation,waveName,Hash(wave),new string('B',64));
            var grant=new ResearchAudioGrant(game.Id,game.Build,rt.AdapterFingerprint,DateTimeOffset.UtcNow.AddMinutes(10).ToUnixTimeMilliseconds(),[receipt]);
            string grantPath=Path.Combine(captureRoot,"grant.json");
            string WriteGrant(ResearchAudioGrant g)
            {
                var bytes=JsonSerializer.SerializeToUtf8Bytes(g);File.WriteAllBytes(grantPath,bytes);
                if(!OperatingSystem.IsWindows())File.SetUnixFileMode(grantPath,UnixFileMode.UserRead|UnixFileMode.UserWrite);
                return Hash(bytes);
            }
            string grantSha=WriteGrant(grant);
            var resolver=new ResearchAudioResolver(captureRoot,grantSha);
            const string plan="""{"first":"inventory","second":"spectrum","skill":"routing"}""";
            const string classify="RECOGNITION: short contact\nRELEVANCE: include\nCATEGORY: Impact\nCERTAINTY: certain\nEVIDENCE: Direct material descriptor and measured contact history.\nSAMPLE_FACT: 0 durationMs 25";
            var transport=new Scripted(new(plan,"stop"),new(classify,"stop"),new("APPROVE","stop"));
            var worker=new LiquidResearchWorker(transport,resolver);string root=Trial("working");
            var profile=await new Profiler(root,game,"",_=>{},()=>worker,cap,observationRoute:ObservationRoute.Engine).Run(default);
            Check(transport.Started&&transport.Disposed&&transport.Calls.Count==3&&worker.NativeResponses.Count==3&&worker.NativeResponses.All(r=>r.Outcome=="complete")&&!transport.Calls[0].wave&&transport.Calls[1].wave&&transport.Calls[2].wave&&
                profile.Classifications is {Length:1}&&profile.Classifications[0] is {Category:Sound.Impact,Certain:true}&&
                new ProfileStore(root).Load(game.Id)?.Classifications?.Single()==profile.Classifications[0]&&
                ProfilingSdk.ReplayLifecycle(profile,history).Peak>0&&worker.Audit.Any(a=>a.Outcome=="review-approve"&&a.AudioSha256==Hash(wave)),
                "actual planning, native classification, independent review, persistence, shutdown or renderer failed");

            LiquidFinal Parse(string json)=>LiquidPinnedResearchTransport.ParseFinal(JsonDocument.Parse(json).RootElement);
            Check(Parse("""{"choices":[{"message":{"content":"APPROVE","reasoning_content":"not final"},"finish_reason":"stop"}]}""") is {Content:"APPROVE",FinishReason:"stop",CarriesAudioOrTool:false}&&
                Parse("""{"choices":[{"message":{"content":null,"reasoning_content":"reason only"},"finish_reason":"length"}]}""") is {Content:null,FinishReason:"length"}&&
                Parse("""{"choices":[{"message":{"content":"APPROVE","audio":{}},"finish_reason":"stop"}]}""").CarriesAudioOrTool&&
                Parse("""{"choices":[{"message":{"content":"APPROVE","tool_calls":[{}]},"finish_reason":"stop"}]}""").CarriesAudioOrTool&&
                Parse("""{"choices":[{},{}]}""").Content==null&&Parse("""{"choices":[{"message":{"content":"APPROVE","content":"STOP"},"finish_reason":"stop"}]}""").Content==null,
                "native response parser must isolate final text and reject nontext output and multi-choice results");
            var invalidTransport=new Scripted(new(plan,"stop"),new(classify,"length"),new("<think>truncated","stop"));
            var invalidWorker=new LiquidResearchWorker(invalidTransport,resolver);string invalidRoot=Trial("invalid");bool rejected=false;
            try{await new Profiler(invalidRoot,game,"",_=>{},()=>invalidWorker,cap,observationRoute:ObservationRoute.Engine).Run(default);}
            catch(InvalidDataException){rejected=true;}
            Check(rejected&&invalidTransport.Disposed&&invalidTransport.Calls.Count==3&&invalidWorker.Audit.Count(a=>a.Outcome=="invalid-final")==2&&
                new ProfileStore(invalidRoot).Load(game.Id)==null,"truncation and thinking failures must not activate or loop");
            var broken=new Scripted{Failure=true};var brokenWorker=new LiquidResearchWorker(broken,resolver);string brokenRoot=Trial("transport");rejected=false;
            try{await new Profiler(brokenRoot,game,"",_=>{},()=>brokenWorker,cap,observationRoute:ObservationRoute.Engine).Run(default);}
            catch(IOException){rejected=true;}
            Check(rejected&&broken.Disposed&&broken.Calls.Count==1&&brokenWorker.Audit.Single().Outcome=="transport-failure"&&new ProfileStore(brokenRoot).Load(game.Id)==null,
                "transport loss is not semantic abstention");

            var forbidden=new Scripted(new LiquidFinal(plan,"stop"));var forbiddenWorker=new LiquidResearchWorker(forbidden,resolver);rejected=false;
            try{await new Profiler(Trial("forbidden"),game,"",_=>{},()=>forbiddenWorker,observationRoute:ObservationRoute.MixedStereo).Run(default);}
            catch(InvalidOperationException){rejected=true;}
            Check(rejected&&!forbidden.Started&&forbidden.Disposed,"fallback must not load an injected research model");
            var source=new ProfilerResearchSource(id,id,history.Provenance,new string('C',64),false,false,
                [new(history.CaptureId,history.SessionId,history.Instance,history.Generation)],JsonSerializer.SerializeToElement(new{observed="controlled"}));
            string mapped=LiquidResearchWorker.MapClassification(classify,source,out string hypothesis,out string recognition);
            Check(hypothesis=="include/Impact/certain"&&recognition=="short contact"&&JsonDocument.Parse(mapped).RootElement.GetProperty("category").GetString()=="Unknown","opaque model hypothesis must not override evidence gate");
            var turn=new ProfilerResearchTurn(ProfilerResearchPhase.Classify,game.Id,game.Build,rt.AdapterFingerprint,[source],"","",JsonSerializer.SerializeToElement(new{}));
            Check(resolver.Resolve(turn,source)?.SequenceEqual(wave)==true&&resolver.Resolve(turn,source with {RetainedInstances=[new(history.CaptureId,Guid.NewGuid(),1,0)]})==null,
                "wave must bind exact retained capture/instance/session");
            File.AppendAllText(wavePath,"changed");rejected=false;
            try{resolver.Resolve(turn,source);}catch(InvalidDataException){rejected=true;}
            Check(rejected,"changed waveform accepted");
            File.WriteAllBytes(wavePath,wave);WriteGrant(grant with {ExpiryUtcMs=DateTimeOffset.UtcNow.AddSeconds(-1).ToUnixTimeMilliseconds()});rejected=false;
            try{resolver.Resolve(turn,source);}catch(InvalidDataException){rejected=true;}
            Check(rejected,"revoked/unpinned grant accepted");
            Console.WriteLine("PASS actual Profiler research seam: scripted native classification/review, exact authorized audio join, no host certainty bypass, bounded malformed/transport failure, persisted digital replay and verified worker disposal (controlled only)");
        }
        finally{temp.Delete(true);}
    }
}
