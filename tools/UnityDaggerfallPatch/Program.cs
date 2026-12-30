// Exact MIT Daggerfall Unity 1.1.1 Linux developer assembly only.
// Calls authorized wrappers on existing game-owned single-source playback;
// no engine/library patch, process injection, asset redistribution, or bypass.
using Mono.Cecil;
using Mono.Cecil.Cil;
using System.Security.Cryptography;
const string expected="7C322122D03C149079EE0D4451C9805331AE92EC9566EF6D7953BF96464DAEE8";
if(args.Length!=3||args[0] is not ("inspect" or "patch"))throw new ArgumentException("inspect|patch <exact original game DLL> <adapter DLL>");
string original=Path.GetFullPath(args[1]),adapter=Path.GetFullPath(args[2]);
if(Path.GetFileName(original)!="Assembly-CSharp.dll"||Path.GetFileName(adapter)!="HapticBridge.Daggerfall.dll"||Path.GetDirectoryName(original)!=Path.GetDirectoryName(adapter)||Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(original)))!=expected)
    throw new InvalidDataException("Exact private developer assembly required.");
using var resolver=new DefaultAssemblyResolver();resolver.AddSearchDirectory(Path.GetDirectoryName(original)!);
using var game=AssemblyDefinition.ReadAssembly(original,new ReaderParameters{AssemblyResolver=resolver,InMemory=true});
using var hooks=AssemblyDefinition.ReadAssembly(adapter,new ReaderParameters{AssemblyResolver=resolver,InMemory=true});
var g=game.MainModule;
IEnumerable<TypeDefinition> Nested(TypeDefinition t)=>new[]{t}.Concat(t.NestedTypes.SelectMany(Nested));
var all=g.Types.SelectMany(Nested).ToArray();
var starter=all.Single(t=>t.FullName=="DaggerfallWorkshop.Game.Utility.StartGameBehaviour").Methods.Single(m=>m.Name=="Start"&&m.Parameters.Count==0);
var input=all.Single(t=>t.FullName=="DaggerfallWorkshop.Game.InputManager").Methods.Single(m=>m.Name=="Update"&&m.Parameters.Count==0);
var foot=all.Single(t=>t.FullName=="DaggerfallWorkshop.Game.PlayerFootsteps");
var effects=all.Single(t=>t.FullName=="UnityEngine.AudioSourceExtensionMethods");
bool Play(Instruction i,int count)=>i.OpCode==OpCodes.Callvirt&&i.Operand is MethodReference m&&m.DeclaringType.FullName=="UnityEngine.AudioSource"&&m.Name=="PlayOneShot"&&m.Parameters.Count==count;
var one=Nested(effects).SelectMany(t=>t.Methods).Where(m=>m.HasBody).SelectMany(m=>m.Body.Instructions).Where(i=>Play(i,1)).ToArray();
var footsteps=foot.Methods.Where(m=>m.HasBody).SelectMany(m=>m.Body.Instructions).Where(i=>Play(i,2)).ToArray();
var inputCall=input.Body.Instructions.Single(i=>i.Operand is MethodReference m&&m.Name=="FindKeyboardActions"&&m.DeclaringType.FullName=="DaggerfallWorkshop.Game.InputManager");
if(one.Length!=1||footsteps.Length!=4||starter.Body.Instructions.Count(i=>i.OpCode==OpCodes.Ret)!=1)
    throw new InvalidDataException($"Released developer source structure mismatch: one-shot={one.Length}, steps={footsteps.Length}");
if(args[0]=="inspect"){
    foreach(var m in new[]{starter,input}.Concat(Nested(effects).SelectMany(t=>t.Methods).Where(m=>m.HasBody&&m.Body.Instructions.Any(i=>Play(i,1)))).Concat(foot.Methods.Where(m=>m.HasBody&&m.Body.Instructions.Any(i=>Play(i,2))))){
        Console.WriteLine(m.FullName);foreach(var i in m.Body.Instructions)Console.WriteLine(i);
    }
    return;
}
string backup=original+".hb-original",pending=original+".hb-pending";
if(File.Exists(backup)||File.Exists(pending))throw new IOException("Previous authorized patch or backup exists.");
var hook=hooks.MainModule.Types.Single(t=>t.Name=="DaggerfallHooks");
MethodReference Ref(string n)=>g.ImportReference(hook.Methods.Single(m=>m.Name==n));
foreach(var i in one){i.OpCode=OpCodes.Call;i.Operand=Ref("OneShot");}
foreach(var i in footsteps){i.OpCode=OpCodes.Call;i.Operand=Ref("Footstep");}
void AppendReturnHook(MethodDefinition method,OpCode arg,string name)
{
    var il=method.Body.GetILProcessor();var ret=method.Body.Instructions.Single(i=>i.OpCode==OpCodes.Ret);
    // Reuse return as hook entry, so any branch to the old return is covered.
    ret.OpCode=arg;ret.Operand=null;
    var call=il.Create(OpCodes.Call,Ref(name));il.InsertAfter(ret,call);il.InsertAfter(call,il.Create(OpCodes.Ret));method.Body.MaxStackSize=Math.Max(method.Body.MaxStackSize,3);
}
AppendReturnHook(starter,OpCodes.Ldarg_0,"Started");
var inputIL=input.Body.GetILProcessor();var receiver=inputIL.Create(OpCodes.Ldarg_0);inputIL.InsertAfter(inputCall,receiver);inputIL.InsertAfter(receiver,inputIL.Create(OpCodes.Call,Ref("TestInput")));
game.Write(pending);
using(var check=AssemblyDefinition.ReadAssembly(pending)){
    var types=check.MainModule.Types.SelectMany(Nested).ToArray();
    var calls=types.SelectMany(t=>t.Methods).Where(m=>m.HasBody).SelectMany(m=>m.Body.Instructions)
        .Select(i=>i.Operand).OfType<MethodReference>().Where(m=>m.DeclaringType.Name=="DaggerfallHooks").ToArray();
    foreach(var (n,c) in new[]{("OneShot",1),("Footstep",4),("Started",1),("TestInput",1)})
        if(calls.Count(m=>m.Name==n)!=c)throw new InvalidDataException("Hook count mismatch: "+n);
}
File.Copy(original,backup,false);File.Move(pending,original,true);
Console.WriteLine("Exact authorized Daggerfall Unity game DLL patched; reversible original retained.");
