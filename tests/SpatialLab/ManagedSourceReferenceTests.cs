using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using HapticBridge.Core.Spatial;

// Controlled stock-shaped code; no game assemblies, raw audio or expected
// qualification labels. The independently pinned loader relation is explicit.
namespace UnityEngine { internal sealed class AudioClip { public string Name=""; } }

internal static class ManagedSourceReferenceTests
{
    private static void Check(bool yes,string message){if(!yes)throw new Exception("Managed reference: "+message);}
    private static string Hash(byte[] b)=>Convert.ToHexString(SHA256.HashData(b));
    internal static async Task Run()
    {
        var dir=Directory.CreateTempSubdirectory("hb-managed-reference-");
        try
        {
            var root=dir.FullName;string exe=Path.Combine(root,"fixture.exe");File.WriteAllText(exe,"Controlled nonexecutable reference fixture");
            string assembly=Path.Combine(root,"FixtureAssembly.dll");File.Copy(typeof(ReferenceFixtureLoader).Assembly.Location,assembly);
            var game=Game.Manual(exe);string fingerprint=new('A',64);var rt=new RuntimeSourceIdentity(EventAdapter.Generic,game.Build,"Unity AudioSource","ELF x64",fingerprint,"Unity Mono 2019.4.40f1");
            var wrapper=typeof(ReferenceFixtureLoader).GetMethod("GetAudioClip",[typeof(ReferenceFixtureSlot)])!;var loader=typeof(ReferenceFixtureLoader).GetMethod("GetAudioClip",[typeof(int)])!;
            var unsigned=typeof(ReferenceFixtureLoader).GetMethod("GetAudioClip",[typeof(uint)])!;
            var pin=new ManagedReferencePin(game.Id,game.Build,fingerprint,"FixtureAssembly.dll",Hash(File.ReadAllBytes(assembly)),wrapper.Module.ModuleVersionId,
                typeof(ReferenceFixtureSlot).FullName!,wrapper.MetadataToken,loader.MetadataToken,Hash(wrapper.GetMethodBody()!.GetILAsByteArray()!),Hash(loader.GetMethodBody()!.GetILAsByteArray()!),
                "FixtureClip",new string('a',40),"Audio/Loader.cs",new string('B',64));
            var power=new double[14];power[3]=1;var points=new[]{new EffectPoint(0,.01,null,.3,power,null,null,1),new EffectPoint(25,.02,null,.3,power,null,null,1)};
            EffectHistory H(int index=5,uint record=500)=>new(4,Guid.NewGuid(),game.Id,game.Build,rt.EngineVersion,rt.RuntimeVersion,"unity.fixture",1,0,Sound.Unknown,
                "AuthorizedFeed.Generic",25,true,points,new($"FixtureClip Index {index} ID {record}",null,"Unity audio object fixture",false,"unity.fixture"),
                SessionId:Guid.NewGuid(),RuntimeAdapterFingerprint:fingerprint);
            ManagedOriginalSlotReceipt P(EffectHistory h,int index=5,uint record=500)=>new(h.CaptureId,h.SessionId,h.Instance,h.Generation,h.GameId,h.Build,fingerprint,pin.AssemblySha256,
                h.Id,h.Discovery!.Name!,index,record,true,new string('C',64));
            var h=H();var proof=P(h);
            IReadOnlyDictionary<string,ManagedReferenceSymbol> Find(ManagedReferencePin? p=null,ManagedOriginalSlotReceipt[]? receipts=null,EffectHistory[]? rows=null)=>
                ManagedSourceReference.Find(game,rt,rows??[h],new(p??pin,receipts??[proof]));
            var symbols=Find();Check(symbols.Count==1&&symbols[h.Id] is {Member:"MetalTap",SlotIndex:5,RecordId:500},"actual metadata lookup, correct index instead of record ID");
            Check(!DiscoveryEvidenceGate.HasCorroboratingContext([h],_=>null),"advisory symbol must not become content-matched asset or grant certainty");
            Check(Find(receipts:[proof with {RecordId=5}]).Count==0&&Find(receipts:[proof with {SlotIndex=500}]).Count==0,"reject index/record domain mismatch");
            Check(Find(receipts:[proof with {OriginalUnreplaced=false}]).Count==0&&Find(receipts:[]).Count==0,"reject replaced or unresolved original acquisition");
            Check(Find(receipts:[proof with {Instance=2}]).Count==0&&Find(receipts:[proof with {SessionId=Guid.NewGuid()}]).Count==0&&Find(receipts:[proof,proof]).Count==0,"reject stale/ambiguous proof");
            var alias=H(6,600);Check(Find(receipts:[P(alias,6,600)],rows:[alias]).Count==0,"aliased enum value rejected");
            Check(Find(rows:[h with {MetadataConflict=true}]).Count==0&&Find(rows:[h with {Complete=false}]).Count==0&&Find(rows:[h with {Build="different"}]).Count==0,"conflicting/incomplete/build-mismatched histories rejected");
            Check(Find(pin with {AssemblySha256=new string('D',64)}).Count==0&&Find(pin with {ModuleVersionId=Guid.NewGuid()}).Count==0&&
                Find(pin with {LoaderIlSha256=new string('E',64)}).Count==0&&Find(pin with {AssemblyRelativePath="../outside.dll"}).Count==0,"assembly/hash/path proof rejected");
            Check(Find(pin with {EnumWrapperToken=unsigned.MetadataToken,WrapperIlSha256=Hash(unsigned.GetMethodBody()!.GetILAsByteArray()!)}).Count==0,"bank ID overload is not enum wrapper");
            Check(Find(rows:[h,h with {CaptureId=Guid.NewGuid()}]).Count==0,"same identity with unresolved competing observation cannot inherit symbolic reference");
            var request=new ManagedReferenceRequest(pin,[proof]);
            var cap=new Capabilities(true,false,"fixture",false,RuntimeAdapter:rt);
            string selector=h.Discovery!.Name+" ["+h.Id+"]";
            string plan="""{"first":"inventory","second":"spectrum","skill":"routing"}""";
            string unknown=JsonSerializer.Serialize(new{tool="classify-discovered",source=selector,category="Unknown",certainty="uncertain",
                reason="Symbol alone and measured intensity do not independently establish the source role."});
            const string activate="""{"action":"activate"}""";
            string cacheName=Hash(Encoding.UTF8.GetBytes(game.Id+"|"+game.Build))+"-F"+fingerprint[..16]+"-"+h.CaptureId.ToString("N")+".hbeffect";
            string Trial(string name)
            {
                var jobRoot=Path.Combine(root,name);var cache=Path.Combine(jobRoot,"cache");Directory.CreateDirectory(cache);
                File.WriteAllText(Path.Combine(cache,cacheName),JsonSerializer.Serialize(h));
                return jobRoot;
            }
            async Task<AdvisoryWorker> Execute(string name,ManagedReferenceRequest? input)
            {
                var jobRoot=Trial(name);
                var worker=new AdvisoryWorker(plan,unknown,activate);
                var report=await new Profiler(jobRoot,game,"",_=>{},()=>worker,cap,observationRoute:ObservationRoute.Engine,managedReferenceResearch:input).Run(default);
                Check(worker.Disposed&&report.Classifications is {Length:1}&&report.Classifications[0] is {Category:Sound.Unknown,Certain:false}&&
                    ProfilingSdk.ReplayLifecycle(report,h).Peak==0,"advisory must not activate an unresolved measured source");
                return worker;
            }
            var ordinary=await Execute("ordinary",null);
            var invalid=await Execute("invalid-request",request with {OriginalReceipts=[]});
            var advisory=await Execute("advisory",request);
            Check(ordinary.Evidence.SequenceEqual(invalid.Evidence)&&ordinary.Schemas.SequenceEqual(invalid.Schemas)&&ordinary.Roles.SequenceEqual(invalid.Roles)&&
                ordinary.Evidence.All(e=>!e.Contains("referenceSymbol",StringComparison.Ordinal)),"ordinary prompt bytes changed for no qualified advisory");
            Check(advisory.Evidence.Count==ordinary.Evidence.Count&&advisory.Schemas.SequenceEqual(ordinary.Schemas)&&advisory.Roles.SequenceEqual(ordinary.Roles)&&
                advisory.Evidence[1].Contains("referenceSymbol",StringComparison.Ordinal)&&advisory.Evidence[1].Contains("MetalTap",StringComparison.Ordinal)&&
                advisory.Schemas.All(s=>!s.Contains("\"Impact\"",StringComparison.Ordinal)&&!s.Contains("inspect-discovery",StringComparison.Ordinal)),
                "actual model prompt advisory or certainty/lookup schema boundary");
            var mutationRoot=Trial("mutation");var changedWorker=new AdvisoryWorker(plan,unknown,activate);
            changedWorker.BeforeAnswer=()=>File.AppendAllText(assembly,"changed");
            bool rejected=false;
            try {await new Profiler(mutationRoot,game,"",_=>{},()=>changedWorker,cap,observationRoute:ObservationRoute.Engine,managedReferenceResearch:request).Run(default);}
            catch(IOException e) when(e.Message.Contains("Pinned managed advisory assembly changed",StringComparison.Ordinal)){rejected=true;}
            Check(rejected&&changedWorker.Disposed&&new ProfileStore(mutationRoot).Load(game.Id)==null&&!ManagedSourceReference.AssemblyMatches(game,pin),
                "mutated full assembly during worker response must reject job before commit");
            Console.WriteLine("PASS actual scripted profiler advisory prompt; no certainty or tactile activation, default prompt/schema bytes identical, changed pin rejected");
            Console.WriteLine("PASS managed source reference metadata-only index and original exact scope; aliases, replacements, conflicts, mismatches and no certainty (controlled only)");
        }
        finally{dir.Delete(true);}
    }
    private sealed class AdvisoryWorker(params string[] answers):IProfilerWorker
    {
        private int next;
        public List<string> Evidence {get;}=[];
        public List<string> Schemas {get;}=[];
        public List<string> Roles {get;}=[];
        public bool Disposed;
        public Action? BeforeAnswer;
        public long PeakBytes=>0;
        public Task Start(string directory,CancellationToken stop)=>Task.CompletedTask;
        public Task<string> Ask(string system,string evidence,object schema,CancellationToken stop)
        {
            Roles.Add(system);Evidence.Add(evidence);Schemas.Add(JsonSerializer.Serialize(schema));BeforeAnswer?.Invoke();
            if(next>=answers.Length)throw new Exception("Unexpected advisory worker response");
            return Task.FromResult(answers[next++]);
        }
        public ValueTask DisposeAsync(){Disposed=true;return ValueTask.CompletedTask;}
    }
}

internal enum ReferenceFixtureSlot { MetalTap=5,TwinA=6,TwinB=6,DoorClose=7 }
internal sealed class ReferenceFixtureLoader
{
    public UnityEngine.AudioClip GetAudioClip(ReferenceFixtureSlot slot)=>GetAudioClip((int)slot);
    public UnityEngine.AudioClip GetAudioClip(int index)=>new(){Name=string.Format("FixtureClip [Index={0}, ID={1}]",index,index*100)};
    public UnityEngine.AudioClip GetAudioClip(uint record)=>GetAudioClip((int)(record/100));
}
