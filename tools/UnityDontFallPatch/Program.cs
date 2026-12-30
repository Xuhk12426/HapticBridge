// Only the exact MIT developer Assembly-CSharp from Don't Fall 1.1 official
// Linux release is accepted. No vendor/runtime binary, process injection,
// generic patching facility, game asset redistribution or bypass.
using Mono.Cecil;
using Mono.Cecil.Cil;
using System.Security.Cryptography;
const string expected="2D275B6F3D821C0F034AEB280B8264CCF1B276014C15A62DC12CD3FA5C26B274";
if(args.Length!=3||args[0] is not ("inspect" or "patch"))throw new ArgumentException("inspect|patch <original developer DLL> <adapter DLL>");
string original=Path.GetFullPath(args[1]), adapter=Path.GetFullPath(args[2]);
if(Path.GetFileName(original)!="Assembly-CSharp.dll"||Path.GetFileName(adapter)!="HapticBridge.DontFall.dll"||Path.GetDirectoryName(original)!=Path.GetDirectoryName(adapter))
    throw new InvalidDataException("Use private copy of exact developer-managed folder.");
if(Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(original)))!=expected)throw new InvalidDataException("Exact original developer DLL hash required.");
using var resolver=new DefaultAssemblyResolver();resolver.AddSearchDirectory(Path.GetDirectoryName(original)!);
using var game=AssemblyDefinition.ReadAssembly(original,new ReaderParameters{AssemblyResolver=resolver,InMemory=true});
using var hooks=AssemblyDefinition.ReadAssembly(adapter,new ReaderParameters{AssemblyResolver=resolver,InMemory=true});
var g=game.MainModule;var baseType=g.Types.Single(t=>t.Name=="BaseSoundController");
var start=baseType.Methods.Single(m=>m.Name=="Start"&&m.Parameters.Count==0);
var play=baseType.Methods.Single(m=>m.Name=="PlaySoundByIndex"&&m.Parameters.Count==2);
var temp=baseType.Fields.Single(f=>f.Name=="tempSoundObj");
var hook=hooks.MainModule.Types.Single(t=>t.Name=="DontFallHooks");
var started=g.ImportReference(hook.Methods.Single(m=>m.Name=="Started"));
var played=g.ImportReference(hook.Methods.Single(m=>m.Name=="Played"));
var axis=g.ImportReference(hook.Methods.Single(m=>m.Name=="TestAxis"));
var input=g.Types.Single(t=>t.Name=="InputHandler").Methods.Single(m=>m.Name=="Update"&&m.Parameters.Count==0);
var axisCalls=input.Body.Instructions.Where(i=>i.OpCode==OpCodes.Call&&i.Operand is MethodReference m&&m.Name=="GetAxis"&&m.DeclaringType.FullName=="UnityEngine.Input").ToArray();
if(axisCalls.Length!=2)throw new InvalidDataException("Original input source shape differs.");
var playCall=play.Body.Instructions.Single(i=>i.OpCode==OpCodes.Callvirt&&i.Operand is MethodReference m&&m.Name=="PlaySound"&&m.DeclaringType.Name=="SoundObject");
if(start.Body.Instructions.Count(i=>i.OpCode==OpCodes.Ret)!=1||play.Body.ExceptionHandlers.Count!=0)
    throw new InvalidDataException("Original code structure mismatch.");
if(args[0]=="inspect"){
    foreach(var method in new[]{start,play}){Console.WriteLine(method.FullName);foreach(var i in method.Body.Instructions)Console.WriteLine(i);}
    return;
}
string backup=original+".hb-original", pending=original+".hb-pending";
if(File.Exists(backup)||File.Exists(pending))throw new IOException("An existing patch/backup must not be overwritten.");
var startIL=start.Body.GetILProcessor();var ret=start.Body.Instructions.Single(i=>i.OpCode==OpCodes.Ret);
startIL.InsertBefore(ret,startIL.Create(OpCodes.Ldarg_0));startIL.InsertBefore(ret,startIL.Create(OpCodes.Call,started));
var il=play.Body.GetILProcessor();var pos=playCall;
foreach(var instruction in new[]{il.Create(OpCodes.Ldarg_0),il.Create(OpCodes.Ldfld,temp),il.Create(OpCodes.Ldarg_1),il.Create(OpCodes.Ldarg_2),il.Create(OpCodes.Call,played)})
{il.InsertAfter(pos,instruction);pos=instruction;}
foreach(var call in axisCalls)call.Operand=axis;
game.Write(pending);
using(var check=AssemblyDefinition.ReadAssembly(pending)){
    var type=check.MainModule.Types.Single(t=>t.Name=="BaseSoundController");
    foreach(var name in new[]{"Started","Played"})
        if(type.Methods.SelectMany(m=>m.HasBody?m.Body.Instructions:Enumerable.Empty<Instruction>()).Count(i=>i.Operand is MethodReference r&&r.DeclaringType.Name=="DontFallHooks"&&r.Name==name)!=1)
            throw new InvalidDataException("Patch verification failed.");
    var patchedInput=check.MainModule.Types.Single(t=>t.Name=="InputHandler").Methods.Single(m=>m.Name=="Update");
    if(patchedInput.Body.Instructions.Count(i=>i.Operand is MethodReference r&&r.DeclaringType.Name=="DontFallHooks"&&r.Name=="TestAxis")!=2)
        throw new InvalidDataException("Input hook verification failed.");
}
File.Copy(original,backup,false);File.Move(pending,original,true);
Console.WriteLine("Exact private developer DLL patched; reversible backup created.");
