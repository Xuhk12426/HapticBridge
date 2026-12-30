// Metadata-only inspection, never execute or load target game assembly.
using HapticBridge.AuthorizedUnity;
using Mono.Cecil;
using System.Reflection.PortableExecutable;
using System.Text.Json;
using System.Security.Cryptography;
if(args.Length!=1)throw new ArgumentException("Exact authorized offline stock Unity managed assembly path");
void Check(bool yes,string name){if(!yes)throw new InvalidDataException(name);}
byte[] direct=[0x02,0x03,0x28,0x01,0x00,0x00,0x06,0x2a];
byte[] guarded=[0x02,0x28,0x02,0,0,0x06,0x2d,0x02,0x14,0x2a,0x02,0x03,0x28,0x01,0,0,0x06,0x2a];
Check(AuthoredClipRelation.TryRead(direct,out int d,out int g)&&d==0x06000001&&g==0,"Direct identity relation");
Check(AuthoredClipRelation.TryRead(guarded,out d,out g)&&d==0x06000001&&g==0x06000002,"Guarded identity relation");
foreach(var altered in new[]{ (Index:7,Byte:(byte)3),(Index:11,Byte:(byte)4),(Index:12,Byte:(byte)0x6f),(Index:16,Byte:(byte)0x0a),(Index:9,Byte:(byte)0x00)}){
 byte[] copy=(byte[])guarded.Clone();copy[altered.Index]=altered.Byte;Check(!AuthoredClipRelation.TryRead(copy,out _,out _),"Reject alternate branch/arg/virtual/memberref/non-return");
}
int gameThread=Environment.CurrentManagedThreadId,authCalls=0;bool grant=true;Func<bool> auth=()=>{authCalls++;return grant;};
Check(AuthoredClipRelation.CanObserve(false,gameThread,auth)&&authCalls==1,"Authorized main thread accepted");
Check(!Task.Run(()=>AuthoredClipRelation.CanObserve(false,gameThread,auth)).GetAwaiter().GetResult()&&authCalls==1,"Off-thread rejected before authorization and object access");
Check(!AuthoredClipRelation.CanObserve(true,gameThread,auth)&&authCalls==1,"Closed observer rejects before authorization");
grant=false;Check(!AuthoredClipRelation.CanObserve(false,gameThread,auth)&&authCalls==2,"Revoked grant rejected");
Check(!AuthoredClipRelation.CanObserve(false,gameThread,()=>throw new InvalidOperationException()),"Unexpected authorization exception fails closed");
var slots=AuthoredClipRelation.UniqueSlots(new KeyValuePair<int,string>[] {new(1,"slot"),new(2,"alias A"),new(2,"alias B"),new(3,null),new(3,"after invalid alias")},5);
Check(slots!=null&&slots.Count==1&&slots[1]=="slot","Aliased values withheld even when one name invalid");
Check(AuthoredClipRelation.UniqueSlots(new KeyValuePair<int,string>[] {new(1,"slot"),new(2,"other")},1)==null,"Metadata constant bound");
var live=new HashSet<object>();var claims=new AuthoredClipClaims<object>(2,clip=>clip!=null&&live.Contains(clip));
object original=new(),otherWrapper=new(),replacement=new(),unrelated=new(),loaderKey=new();live.UnionWith([original,otherWrapper,replacement,unrelated]);
var first=claims.Offer(1,original,loaderKey,9,"authored slot");
Check(first.State==AuthoredSlotState.MatchedNumericArgument&&ReferenceEquals(claims.Lookup(1,original),first),"Actual returned object gets advisory numeric provenance");
Check(claims.Lookup(1,otherWrapper)==null,"Same numerical ID but different object cannot inherit");
var revoked=claims.Offer(1,otherWrapper,loaderKey,9,"authored slot");
Check(revoked.State==AuthoredSlotState.Conflict&&revoked.Revision>first.Revision&&ReferenceEquals(claims.Lookup(1,original),revoked),"Conflicting wrapper invalidates earlier revision");
Check(claims.Offer(1,original,loaderKey,9,"authored slot")==null&&claims.Lookup(1,original).State==AuthoredSlotState.Conflict,"Conflict sticky for actual live object");
live.Remove(original);var fresh=claims.Offer(1,replacement,loaderKey,9,"authored slot");
Check(fresh.State==AuthoredSlotState.MatchedNumericArgument&&fresh.Revision>revoked.Revision,"Reused ID after destruction gets only newly observed candidate");
var conflict=claims.Offer(1,replacement,loaderKey,10,null);
Check(conflict.State==AuthoredSlotState.Conflict&&conflict.Label==null&&conflict.Revision>fresh.Revision,"A→play→unknown/alias subsequent argument revokes earlier candidate");
var unknown=claims.Offer(2,unrelated,loaderKey,8,null);
Check(unknown.State==AuthoredSlotState.UnknownArgument&&unknown.Label==null,"No fabricated label for unknown or aliased value");
Check(claims.Offer(3,otherWrapper,loaderKey,7,"third slot")==null&&claims.Lookup(3,otherWrapper)==null,"Bounded cache refuses over-capacity claim");
claims.Clear();Check(claims.Lookup(1,replacement)==null,"Deactivation clears all claims");
object bankA=new(),bankB=new();
var bankClaim=claims.Offer(1,replacement,loaderKey,9,"candidate",bankA);
var bankConflict=claims.Offer(1,replacement,loaderKey,9,"candidate",bankB);
Check(bankConflict.State==AuthoredSlotState.Conflict&&bankConflict.Revision>bankClaim.Revision,"Same object and argument through different loader receiver is ambiguous");
int reads=0;
var nearest=AuthoredCallsiteSampling.Nearest(20,i=>{reads++;return i==2?new CallsiteFrame(true,0x06000009,18):new CallsiteFrame(false,0,-1);});
Check(nearest.State==CallsiteState.ObservedPinnedFrame&&nearest.Token==0x06000009&&nearest.IlOffset==18&&reads==3,"Nearest exact pinned frame only");
reads=0;Check(AuthoredCallsiteSampling.Nearest(30,i=>{reads++;return i==17?new CallsiteFrame(true,0x06000009,18):new CallsiteFrame(false,0,-1);}).State==CallsiteState.Unknown&&reads==16,"Shallow inspected frame bound");
Check(AuthoredCallsiteSampling.Nearest(2,i=>i==0?new CallsiteFrame(true,0x0a000001,2):new CallsiteFrame(true,0x06000002,4)).State==CallsiteState.Unknown,"Invalid nearest pinned frame never skipped to plausible farther frame");
Check(AuthoredCallsiteSampling.Nearest(1,i=>new CallsiteFrame(true,0x06000005,-5)).IlOffset==-1,"Runtime IL offset unavailable stays unknown");
var sampler=new AuthoredCallsiteSampling();for(int i=0;i<AuthoredCallsiteSampling.SampleLimit;i++){Check(sampler.TrySample(null,out var noPin,out _)&&noPin.State==CallsiteState.Unknown,"No pinned module means unknown diagnostic");sampler.RecordDiagnosticTicks(i+1);}
Check(!sampler.TrySample(null,out _,out _)&&sampler.Samples==128&&sampler.Skipped==1&&sampler.Observed==0&&sampler.Summary().Contains("diagnosticRecorded=128")&&sampler.Summary().Contains("diagnosticMaxTicks=128"),"Global sample bound, skipped count and separate diagnostic timing");
using var file=File.OpenRead(args[0]);using var pe=new PEReader(file);
using var a=AssemblyDefinition.ReadAssembly(args[0]);
var types=a.MainModule.GetTypes().ToDictionary(t=>t.FullName);
var candidates=new List<object>();var rejected=new List<object>();var relations=new Dictionary<int,HashSet<string>>();
bool Clip(MethodDefinition m)=>m.ReturnType.FullName=="UnityEngine.AudioClip"&&m.ReturnType.Scope.Name is "UnityEngine.AudioModule" or "UnityEngine";
bool Signature(MethodDefinition m,TypeDefinition t,MetadataType arg)=>m.IsPublic&&!m.IsStatic&&!m.IsAbstract&&!m.HasGenericParameters&&m.DeclaringType==t&&Clip(m)&&m.Parameters.Count==1&&m.Parameters[0].ParameterType.MetadataType==arg&&!m.Parameters[0].IsOut;
foreach(var t in types.Values)
foreach(var m in t.Methods.Where(m=>m.IsPublic&&!m.IsStatic&&!m.IsAbstract&&!m.HasGenericParameters&&m.HasBody&&Clip(m)&&m.Parameters.Count==1)){
 var arg=m.Parameters[0].ParameterType;
 bool typed=types.TryGetValue(arg.FullName,out var domain)&&domain.IsEnum&&domain.Fields.Any(f=>f.Name=="value__"&&f.FieldType.MetadataType==MetadataType.Int32);
 if(!typed&&arg.MetadataType!=MetadataType.UInt32)continue;
 byte[] il=System.Reflection.Metadata.PEReaderExtensions.GetMethodBody(pe,m.RVA).GetILBytes()??[];
 string why="Not unique direct same-receiver enum to Int32 delegation";
 if(!typed)why="Unsigned bank ID is not a typed Int32 enum domain";
 else if(m.Body.ExceptionHandlers.Count==0&&m.Body.Variables.Count==0&&AuthoredClipRelation.TryRead(il,out int loaderToken,out int guardToken)&&a.MainModule.LookupToken(loaderToken) is MethodDefinition loader&&Signature(loader,t,MetadataType.Int32)&&loader.Name==m.Name&&loader.HasBody&&
 (guardToken==0||a.MainModule.LookupToken(guardToken) is MethodDefinition guard&&guard.DeclaringType==t&&!guard.IsStatic&&!guard.HasGenericParameters&&guard.ReturnType.MetadataType==MetadataType.Boolean&&guard.Parameters.Count==0)){
   if(!relations.TryGetValue(loaderToken,out var domains))relations[loaderToken]=domains=[];
   domains.Add(domain!.FullName);
   var groups=domain.Fields.Where(f=>f.IsLiteral&&f.IsPublic&&f.Constant is int).GroupBy(f=>(int)f.Constant).ToArray();
   // No member names/qualification labels exported: actual domain name and
   // counts prove structural relation without feeding the sealed truth.
   candidates.Add(new{Wrapper=m.FullName,WrapperToken=m.MetadataToken.ToInt32(),Loader=loader.FullName,LoaderToken=loaderToken,GuardToken=guardToken,EnumDomain=domain.FullName,UniqueValues=groups.Count(x=>x.Count()==1),AliasedValues=groups.Count(x=>x.Count()>1),IlHex=Convert.ToHexString(il)});
   continue;
 }
 rejected.Add(new{Method=m.FullName,Token=m.MetadataToken.ToInt32(),Reason=why,IlHex=Convert.ToHexString(il)});
}
Console.WriteLine(JsonSerializer.Serialize(new{AssemblySha256=Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(args[0]))),ModuleVersionId=a.MainModule.Mvid,MetadataOnly=true,ParserControls=true,RuntimeClaimLogicControls=true,CallbackGuardControls=true,CallsiteSelectionControls=true,AcceptedCandidateRelations=candidates,AmbiguousLoaders=relations.Where(x=>x.Value.Count>1).Select(x=>x.Key),RejectedRelevantOverloads=rejected,Scope="Structural relation only; no runtime calls, authored classification or live acquisition claimed"},new JsonSerializerOptions{WriteIndented=true}));
