using System.Reflection;
using System.Security.Cryptography;
using HapticBridge.Core.Spatial;

// Controlled stock-shaped code; no game assemblies, raw audio or expected
// qualification labels. The independently pinned loader relation is explicit.
namespace UnityEngine { internal sealed class AudioClip { public string Name=""; } }

internal static class ManagedSourceReferenceTests
{
    private static void Check(bool yes,string message){if(!yes)throw new Exception("Managed reference: "+message);}
    private static string Hash(byte[] b)=>Convert.ToHexString(SHA256.HashData(b));
    internal static void Run()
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
            EffectHistory H(int index=5,uint record=500)=>new(3,Guid.NewGuid(),game.Id,game.Build,rt.EngineVersion,rt.RuntimeVersion,"unity.fixture",1,0,Sound.Unknown,
                "AuthorizedFeed.Generic",25,true,points,new($"FixtureClip Index {index} ID {record}",null,"Unity audio object fixture",false),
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
            Console.WriteLine("PASS managed source reference metadata-only index and original exact scope; aliases, replacements, conflicts, mismatches and no certainty (controlled only)");
        }
        finally{dir.Delete(true);}
    }
}

internal enum ReferenceFixtureSlot { MetalTap=5,TwinA=6,TwinB=6,DoorClose=7 }
internal sealed class ReferenceFixtureLoader
{
    public UnityEngine.AudioClip GetAudioClip(ReferenceFixtureSlot slot)=>GetAudioClip((int)slot);
    public UnityEngine.AudioClip GetAudioClip(int index)=>new(){Name=string.Format("FixtureClip [Index={0}, ID={1}]",index,index*100)};
    public UnityEngine.AudioClip GetAudioClip(uint record)=>GetAudioClip((int)(record/100));
}
