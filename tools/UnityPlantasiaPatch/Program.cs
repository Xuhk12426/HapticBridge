// Exact developer-owned Plantasia v1.11 (CC0) assembly only. No engine
// binary modification or arbitrary patching/injection facility.
using Mono.Cecil;
using Mono.Cecil.Cil;
using System.Security.Cryptography;
const string expected="16BC91A359E5992AF9DF0CAF2895ABFCA55F1CEFF8CD7EAB49D30EEA5FC67B5A";
if(args.Length<2||args[0] is not ("inspect" or "patch"))throw new ArgumentException("inspect|patch <exact original Assembly-CSharp.dll> [adapter DLL]");
string original=Path.GetFullPath(args[1]);
if(Path.GetFileName(original)!="Assembly-CSharp.dll"||Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(original)))!=expected)
    throw new InvalidDataException("Exact private developer assembly required.");
using var resolver=new DefaultAssemblyResolver();resolver.AddSearchDirectory(Path.GetDirectoryName(original)!);
using var game=AssemblyDefinition.ReadAssembly(original,new ReaderParameters{AssemblyResolver=resolver,InMemory=true});
var g=game.MainModule;var type=g.Types.Single(t=>t.Name=="AudioManager");
var start=type.Methods.Single(m=>m.Name=="Awake"&&m.Parameters.Count==0);
var play=type.Methods.Single(m=>m.Name=="PlaySfx"&&m.Parameters.Count==3);
if(args[0]=="inspect"){
    foreach(var method in new[]{start,play}){Console.WriteLine(method.FullName);
        foreach(var local in method.Body.Variables)Console.WriteLine("local "+local.Index+" "+local.VariableType.FullName);
        foreach(var i in method.Body.Instructions)Console.WriteLine(i);}
    return;
}
if(args.Length!=3)throw new ArgumentException("Expected private adapter DLL.");
string adapter=Path.GetFullPath(args[2]);
if(Path.GetFileName(adapter)!="HapticBridge.Plantasia.dll"||Path.GetDirectoryName(adapter)!=Path.GetDirectoryName(original))
    throw new InvalidDataException("Adapter must be beside the private developer assembly.");
using var hooks=AssemblyDefinition.ReadAssembly(adapter,new ReaderParameters{AssemblyResolver=resolver,InMemory=true});
var hook=hooks.MainModule.Types.Single(t=>t.Name=="PlantasiaHooks");
var started=g.ImportReference(hook.Methods.Single(m=>m.Name=="Started"));
var played=g.ImportReference(hook.Methods.Single(m=>m.Name=="Played"));
var ret=start.Body.Instructions.Single(i=>i.OpCode==OpCodes.Ret);
var playCall=play.Body.Instructions.Single(i=>i.OpCode==OpCodes.Callvirt&&i.Operand is MethodReference m&&m.Name=="PlayOneShot"&&m.DeclaringType.FullName=="UnityEngine.AudioSource");
var timeCall=play.Body.Instructions.Single(i=>i.OpCode==OpCodes.Callvirt&&i.Operand is MethodReference m&&m.Name=="set_time"&&m.DeclaringType.FullName=="UnityEngine.AudioSource");
if(play.Body.Variables.Count!=2||play.Body.Variables[0].VariableType.FullName!="UnityEngine.AudioClip"||
    play.Body.Variables[1].VariableType.FullName!="UnityEngine.AudioSource"||timeCall.Offset<=playCall.Offset||
    play.Body.ExceptionHandlers.Count!=0)throw new InvalidDataException("Original PlaySfx code structure mismatch.");
string backup=original+".hb-original",pending=original+".hb-pending";
if(File.Exists(backup)||File.Exists(pending))throw new IOException("An existing private patch or backup must not be overwritten.");
// Awake's finally-leave branches target the original ret. Reuse that
// instruction as the hook entry so normal control flow cannot skip it.
var awakeIL=start.Body.GetILProcessor();
ret.OpCode=OpCodes.Ldarg_0;ret.Operand=null;
var call=awakeIL.Create(OpCodes.Call,started);awakeIL.InsertAfter(ret,call);awakeIL.InsertAfter(call,awakeIL.Create(OpCodes.Ret));
var il=play.Body.GetILProcessor();var pos=timeCall;
foreach(var instruction in new[]{il.Create(OpCodes.Ldloc_1),il.Create(OpCodes.Ldloc_0),il.Create(OpCodes.Ldarg_2),il.Create(OpCodes.Ldarg_3),il.Create(OpCodes.Call,played)})
{il.InsertAfter(pos,instruction);pos=instruction;}
game.Write(pending);
using(var check=AssemblyDefinition.ReadAssembly(pending)){
    var t=check.MainModule.Types.Single(x=>x.Name=="AudioManager");
    foreach(var n in new[]{"Started","Played"})
        if(t.Methods.SelectMany(m=>m.HasBody?m.Body.Instructions:Enumerable.Empty<Instruction>()).Count(i=>i.Operand is MethodReference r&&r.DeclaringType.Name=="PlantasiaHooks"&&r.Name==n)!=1)
            throw new InvalidDataException("Exact hook verification failed.");
}
File.Copy(original,backup,false);File.Move(pending,original,true);
Console.WriteLine("Exact authorized developer assembly patched with reversible original.");
