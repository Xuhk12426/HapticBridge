using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using HapticBridge.Core.Spatial;

// Model-free boundary fixtures. No fixture constructs or forges an actual
// legacy research token, actual raw capture or production eligibility.
internal static class OpenAL123OfflineProfilerTests
{
    private static void Check(bool ok,string why){if(!ok)throw new InvalidDataException("Legacy offline policy: "+why);}
    private static void Reject(Action task){try{task();}catch(Exception ex)when(ex is InvalidDataException or IOException or InvalidOperationException or UnauthorizedAccessException){return;}throw new InvalidDataException("Expected controlled rejection");}
    private static async Task RejectAsync(Func<Task> task){try{await task();}catch(Exception ex)when(ex is InvalidDataException or IOException or InvalidOperationException or UnauthorizedAccessException){return;}throw new InvalidDataException("Expected controlled rejection");}
    internal static async Task Run()
    {
        string session=Guid.NewGuid().ToString("N");byte[] feed="{\"HapticBridgeEpoch\":1}\n{\"controlled\":true}\n"u8.ToArray();
        string hash=Convert.ToHexString(SHA256.HashData(feed));
        byte[] Exit(int code,string digest,string nonce,long pid)=>Encoding.UTF8.GetBytes(JsonSerializer.Serialize(new{session=nonce,exitCode=code,pid,feedSha256=digest})+"\n");
        Check(OpenAL123ResearchScope.VerifySettledReceipt(Exit(0,hash,session,123),feed,session,123,false)==1,"structural normal settled receipt only");
        Reject(()=>OpenAL123ResearchScope.VerifySettledReceipt(Exit(143,hash,session,123),feed,session,123,false));
        Reject(()=>OpenAL123ResearchScope.VerifySettledReceipt(Exit(0,hash,session,123),feed,session,123,true));
        Reject(()=>OpenAL123ResearchScope.VerifySettledReceipt(Exit(0,new string('0',64),session,123),feed,session,123,false));
        Reject(()=>OpenAL123ResearchScope.VerifySettledReceipt(Exit(0,hash,"other",123),feed,session,123,false));
        Reject(()=>OpenAL123ResearchScope.VerifySettledReceipt(Exit(0,hash,session,124),feed,session,123,false));
        var temp=Directory.CreateTempSubdirectory("hb-legacy-offline-policy-");
        try
        {
            string exe=Path.Combine(temp.FullName,"fixture.exe");File.WriteAllText(exe,"nonexecuting controlled fixture");var game=Game.Manual(exe);
            var legacy=new RuntimeSourceIdentity(EventAdapter.OpenAL,game.Build,"OpenAL Soft 1.23.1 (research-only)","ELF x64",OpenAL123ResearchScope.LibrarySha);
            Check(!legacy.Matches(game)&&!legacy.HasPlayableProfile(game,SpatialProfile.Universal),"public legacy runtime remains nonmatching");
            string unallowed=Path.Combine(temp.FullName,"production");
            Reject(()=>{_ = new Observations(unallowed,game,runtime:legacy);});
            bool factoryInvoked=false;
            await RejectAsync(()=>new Profiler(unallowed,game,"",_=>{},()=>{factoryInvoked=true;throw new Exception("must not create worker");},
                new Capabilities(true,false,"fixture",false,RuntimeAdapter:legacy),observationRoute:ObservationRoute.Engine).Run(default));
            Check(!factoryInvoked&&!Directory.Exists(unallowed),"public legacy Profiler rejects before worker or cache");
            Reject(()=>OpenAL123ResearchScope.Open(game,exe,temp.FullName,new string('0',64)));
            string root=Path.Combine(temp.FullName,"profile");Directory.CreateDirectory(root);
            var store=new ProfileStore(root);var candidate=SpatialProfile.Universal with{GameId=game.Id,Build=game.Build,RuntimeAdapterFingerprint=legacy.AdapterFingerprint,Route=ProfileRoute.Engine};
            string marker=Path.Combine(root,"liquid-research-root.json"),journal=Path.Combine(root,game.Id+".commit");
            Reject(()=>store.SaveFreshResearchIfUnchanged(game.Id,candidate,ProfileStore.Fingerprint(null),()=>{},()=>{}));
            File.WriteAllText(marker,"controlled marker, NOT an actual scope");File.WriteAllText(journal,"controlled journal sentinel");
            await RejectAsync(()=>Profiler.RecoverPending(root,game));
            Check(File.ReadAllText(journal)=="controlled journal sentinel"&&store.Load(game.Id)==null,"ordinary recovery cannot change a marked private journal");
            File.Delete(journal);
            Reject(()=>store.SaveFreshResearchIfUnchanged(game.Id,candidate,ProfileStore.Fingerprint(null),()=>throw new IOException("controlled precommit revoke"),()=>{}));
            Check(store.Load(game.Id)==null,"precommit revoke leaves no profile");
            Reject(()=>store.SaveFreshResearchIfUnchanged(game.Id,candidate,ProfileStore.Fingerprint(null),()=>{},()=>throw new IOException("controlled postwrite revoke")));
            Check(store.Load(game.Id)==null&&store.Load(game.Id,true)==null,"postwrite revoke removes exact new profile");
            store.SaveFreshResearchIfUnchanged(game.Id,candidate,ProfileStore.Fingerprint(null),()=>{},()=>{});
            Check(ProfileStore.Fingerprint(store.Load(game.Id))==ProfileStore.Fingerprint(candidate),"fresh private profile storage only");
            // Model-free simulation of a failed worker disposal after guarded
            // replacement: the caller has exact commit fingerprint, removes
            // only its own profile and dependent private knowledge/journal.
            string committed=ProfileStore.Fingerprint(candidate),knowledge=Path.Combine(root,game.Id+".knowledge");
            File.WriteAllText(knowledge,"controlled fresh knowledge");File.WriteAllText(journal,"controlled fresh journal");
            store.DiscardFreshResearchResult(game.Id,committed);
            Check(store.Load(game.Id)==null&&!File.Exists(knowledge)&&!File.Exists(journal),"failed postcommit job leaves no reusable candidate or knowledge");
            store.SaveFreshResearchIfUnchanged(game.Id,candidate,ProfileStore.Fingerprint(null),()=>{},()=>{});
            var other=candidate with{Strength=.2};store.Save(game.Id,other);
            store.DiscardFreshResearchResult(game.Id,ProfileStore.Fingerprint(candidate));
            Check(ProfileStore.Fingerprint(store.Load(game.Id))==ProfileStore.Fingerprint(other),"never delete a different profile or backup");
            Reject(()=>store.SaveFreshResearchIfUnchanged(game.Id,candidate,ProfileStore.Fingerprint(null),()=>{},()=>{}));
        }
        finally{temp.Delete(true);}
        Console.WriteLine("PASS controlled legacy offline normal-exit/tamper/production rejection, marked recovery and fresh profile revoke guards; no actual token, capture, model or runtime qualification.");
    }
}
